import pytest

from reviewbench.route import _f1, paired_pick, rank_candidates


def _row(task, sim, reviewer, prompt="neutral", tp=0, fn=0, fp=0, tn=0, cost=0.0):
    return {"task": task, "sim": sim, "reviewer": reviewer, "prompt": prompt,
            "tp": tp, "fn": fn, "fp": fp, "tn": tn, "cost": cost}


def test_f1_matches_scoring_definition():
    assert _f1(8, 2, 2) == pytest.approx(0.8)
    assert _f1(0, 5, 3) is None  # no true positive: undefined, as scoring.f1


def test_rank_candidates_grows_each_candidate_until_min_calls_and_drops_thin_ones():
    rows = [
        _row("T1", 0.99, "a", tp=1, fn=0, fp=0, tn=1),
        _row("T2", 0.98, "a", tp=1, fn=0, fp=1, tn=0),
        _row("T3", 0.90, "a", tp=0, fn=5, fp=5, tn=0),  # not reached: "a" already has 2 buggy + 2 correct
        _row("T1", 0.99, "b", tp=1, fn=0, fp=0, tn=1),  # "b" never reaches 2 + 2
    ]
    cands = rank_candidates(rows, min_calls=2)
    assert [c["reviewer"] for c in cands] == ["a/neutral"]
    a = cands[0]
    assert (a["n_buggy"], a["n_correct"], a["n_tasks"]) == (2, 2, 2)
    assert a["false_alarm_rate"] == 0.5


def test_shrinkage_stops_a_few_lucky_local_calls_from_winning():
    rows = [_row("T1", 0.99, "lucky", tp=2, fn=0, fp=0, tn=2), _row("T1", 0.99, "solid", tp=2, fn=0, fp=1, tn=1)]
    prior = {"lucky/neutral": {"catch_rate": 0.3, "false_alarm_rate": 0.5},
             "solid/neutral": {"catch_rate": 0.9, "false_alarm_rate": 0.1}}
    assert rank_candidates(rows, 2)[0]["reviewer"] == "lucky/neutral"
    assert rank_candidates(rows, 2, prior, prior_weight=50)[0]["reviewer"] == "solid/neutral"


def _counts(tp, fn, fp, tn, cost=0.0):
    return {"tp": tp, "fn": fn, "fp": fp, "tn": tn, "cost": cost}


def test_paired_pick_compares_only_on_shared_samples():
    # "x/adversarial" looks best overall, but only ran on an easy set; on the samples it shares with the base it
    # is no better, so the base (best neutral) stays.
    totals = {"a/neutral": _counts(70, 30, 10, 90), "b/neutral": _counts(60, 40, 10, 90),
              "x/adversarial": _counts(19, 1, 0, 20)}
    paired = {("a/neutral", "x/adversarial"): {"T1": (_counts(9, 1, 0, 10), _counts(9, 1, 0, 10))},
              ("a/neutral", "b/neutral"): {"T1": (_counts(70, 30, 10, 90), _counts(60, 40, 10, 90))}}
    assert paired_pick(totals, paired, 0.02)[0] == "a/neutral"

    paired[("a/neutral", "x/adversarial")] = {"T1": (_counts(5, 5, 2, 8), _counts(9, 1, 0, 10))}
    name, reason = paired_pick(totals, paired, 0.02)
    assert name == "x/adversarial" and "both reviewed" in reason
    assert paired_pick(totals, paired, 0.02, exclude_task="T1")[0] == "a/neutral"  # held-out task removed


def test_route_picks_only_among_available_reviewers(tmp_path):
    import relate

    from reviewbench.graph import build
    from reviewbench.route import route
    from tests.test_graph import _call, _sample, _write_jsonl

    code = "def f(xs):\n    return sum(xs)\n"
    _write_jsonl(tmp_path / "data/samples_v1.jsonl", [
        {**_sample("HumanEval/0#correct", False), "code": code},
        {**_sample("HumanEval/0#off_by_one", True, "off_by_one", 2), "code": code}])
    good = [_call("HumanEval/0#correct", False, "OK"), _call("HumanEval/0#off_by_one", True, "BUG", 2, 2)]
    weak = [dict(c, reviewer="gemini", model="flash") for c in
            (_call("HumanEval/0#correct", False, "BUG"), _call("HumanEval/0#off_by_one", True, "BUG", 2, 2))]
    _write_jsonl(tmp_path / "results/ollama-full-v1/calls.jsonl", good)
    _write_jsonl(tmp_path / "results/gemini-full-v1/calls.jsonl", weak)
    db = relate.connect(":memory:")
    build(db, tmp_path)
    kw = {"min_calls": 1, "prior_weight": 0.0}
    assert route(db, code, **kw)["recommendation"]["reviewer"] == "ollama"
    assert route(db, code, available=["gemini"], **kw)["recommendation"]["reviewer"] == "gemini"
    assert route(db, code, available=[], **kw)["recommendation"] is None


def _backtest_db(tmp_path):
    """Three tasks reviewed by gemini (always right by test label) and ollama (misses the bug of task 1).
    Task 1's failing solution is adjudicated `reference_bug`: the test is wrong, the code is correct.
    Task 3's is `arguable`."""
    import json

    import relate

    from reviewbench.graph import build
    from tests.test_graph import _call, _sample, _write_jsonl

    code = "def f(xs):\n    return sum(xs)\n"
    samples, calls = [], []
    for i in (1, 2, 3):
        good, bad = f"Mbpp/{i}#correct", f"Mbpp/{i}#natural"
        samples += [{**_sample(good, False), "code": code}, {**_sample(bad, True, "natural"), "code": code}]
        calls += [_call(good, False, "OK"), _call(bad, True, "OK" if i == 1 else "BUG"),
                  dict(_call(good, False, "OK"), reviewer="gemini", model="flash"),
                  dict(_call(bad, True, "BUG"), reviewer="gemini", model="flash")]
    _write_jsonl(tmp_path / "data/natural_mbpp_v1.jsonl", samples)
    _write_jsonl(tmp_path / "results/natural-mbpp-v1/calls.jsonl", calls)
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/natural_mbpp_v1_adjudication.json").write_text(json.dumps(
        {"Mbpp/1#natural": "reference_bug", "Mbpp/2#natural": "claude_bug", "Mbpp/3#natural": "arguable"}))
    db = relate.connect(":memory:")
    build(db, tmp_path)
    return db


def test_backtest_against_a_fixed_baseline(tmp_path):
    from reviewbench.route import backtest

    db = _backtest_db(tmp_path)
    fixed = backtest(db, [(1, 0.0)], baseline="ollama/neutral")[(1, 0.0)]["global"]
    assert fixed["catch_rate"] == pytest.approx(2 / 3)  # ollama's own score, although gemini is the better pick
    with pytest.raises(ValueError, match="unknown baseline"):
        backtest(db, [(1, 0.0)], baseline="nope/x")


def test_backtest_on_adjudicated_labels(tmp_path):
    from reviewbench.route import backtest

    db = _backtest_db(tmp_path)
    res = backtest(db, [(1, 0.0)], baseline="gemini/neutral", adjudicated=True)[(1, 0.0)]["global"]
    # reference_bug counts as correct code (gemini's BUG there is a false alarm), arguable is left out
    assert (res["n_buggy"], res["n_correct"]) == (1, 4)
    assert res["false_alarm_rate"] == pytest.approx(1 / 4)


def test_backtest_reports_which_candidates_the_global_side_used(tmp_path):
    from reviewbench.route import backtest

    res = backtest(_backtest_db(tmp_path), [(1, 0.0)], baseline="ollama/neutral")[(1, 0.0)]
    assert res["global_picks"] == {"ollama/neutral": 3}
