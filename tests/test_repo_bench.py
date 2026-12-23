import json
import sys

import pytest

from reviewbench.repo_bench import _evidence, build, judge_rows, context_of, report, run_tests, targets, work_copy
from reviewbench.reviewers.base import ReviewResult

CALC = '''"""Prices."""
RATE = 2


def double(x):
    """Twice x."""
    return x * RATE


def total(xs, limit=10):
    """Sum of the doubled values, at most `limit`."""
    result = 0
    for x in xs:
        result = result + double(x)
    if result > limit:
        return limit
    return result


class Cart:
    def __init__(self, items):
        self.items = items

    def first(self, n):
        """The first n items."""
        if n < 0:
            return []
        return self.items[:n]
'''
TESTS = '''from calc import Cart, total


def test_total():
    assert total([1, 2]) == 6 and total([9]) == 10 and total([5]) == 10 and total([]) == 0


def test_cart():
    assert Cart([1, 2, 3]).first(2) == [1, 2] and Cart([1]).first(-1) == [] and Cart([1]).first(0) == []
'''


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "shop"
    (root / "tests").mkdir(parents=True)
    (root / "calc.py").write_text(CALC, encoding="utf-8")
    (root / "tests" / "test_calc.py").write_text(TESTS, encoding="utf-8")
    (root / ".env").write_text("SECRET=1", encoding="utf-8")
    (root / ".venv" / "lib").mkdir(parents=True)
    (root / ".venv" / "lib" / "x.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    return root


def test_the_copy_leaves_out_secrets_and_environments(repo, tmp_path):
    copy = work_copy(repo, tmp_path / "w")
    assert (copy / "calc.py").exists() and not (copy / ".env").exists() and not (copy / ".venv").exists()


def test_targets_are_functions_outside_the_tests(repo):
    assert [(p, name) for p, name in targets(repo)] == [("calc.py", "double"), ("calc.py", "total"),
                                                       ("calc.py", "Cart.__init__"), ("calc.py", "Cart.first")]


def test_context_shows_what_the_function_uses_but_not_its_code():
    text = context_of(CALC, "total")
    assert "def double(x)" in text and "Twice x." in text and "limit" not in text and "RATE" not in text
    assert "RATE = 2" in context_of(CALC, "double")
    assert "class Cart" in context_of(CALC, "Cart.first") and "def __init__(self, items)" in context_of(CALC, "Cart.first")


def test_build_makes_pairs_whose_bug_the_tests_catch_and_never_touches_the_repo(repo, tmp_path):
    copy = work_copy(repo, tmp_path / "w")
    samples = build(copy, n_bugs=3, python=sys.executable, command=None, seed=1)
    assert (repo / "calc.py").read_text(encoding="utf-8") == CALC == (copy / "calc.py").read_text(encoding="utf-8")
    assert 2 <= len(samples) <= 6 and len(samples) % 2 == 0
    for good, bad in zip(samples[::2], samples[1::2]):
        assert "one function of a larger project" in good["task_prompt"]
        assert not good["is_buggy"] and bad["is_buggy"] and good["task_prompt"] == bad["task_prompt"]
        a, b = good["code"].splitlines(), bad["code"].splitlines()
        assert a != b and 1 <= bad["bug_line"] <= len(b) and bad["evidence"] and "test_calc" in bad["evidence"]
        if bad["bug_type"] != "remove_branch":
            assert [i for i, (x, y) in enumerate(zip(a, b), 1) if x != y] == [bad["bug_line"]]
    assert "Cart.__init__" not in {s["task_id"].split("::")[1] for s in samples}  # nothing to change in it


def test_failing_or_missing_tests_stop_before_any_bug_is_made(repo, tmp_path):
    copy = work_copy(repo, tmp_path / "w")
    (copy / "tests" / "test_calc.py").write_text("def test_x():\n    assert False\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="must pass"):
        build(copy, 2, sys.executable, None, 1)
    (copy / "tests" / "test_calc.py").unlink()
    with pytest.raises(RuntimeError, match="must pass"):
        build(copy, 2, sys.executable, None, 1)


def test_a_test_run_that_hangs_is_stopped(repo, tmp_path):
    copy = work_copy(repo, tmp_path / "w")
    (copy / "tests" / "test_calc.py").write_text("import time\ndef test_x():\n    time.sleep(60)\n", encoding="utf-8")
    assert run_tests(copy, sys.executable, None, 3)[0] is None


def _call(sample, reviewer, verdict, text="why", line=1, cost=0.01):
    return {"sample_id": sample["sample_id"], "reviewer": reviewer, "verdict": verdict, "explanation": text,
            "reported_line": line, "cost_usd": cost, "error": None, "is_buggy": sample["is_buggy"]}


SAMPLES = [
    {"sample_id": "a.py::f#correct", "task_id": "a.py::f", "task_prompt": "T", "code": "x = 1\n", "is_buggy": False,
     "bug_type": None, "bug_line": None, "mutation": None, "evidence": None},
    {"sample_id": "a.py::f#arith_op", "task_id": "a.py::f", "task_prompt": "T", "code": "x = 2\n", "is_buggy": True,
     "bug_type": "arith_op", "bug_line": 1, "mutation": "- x = 1\n+ x = 2", "evidence": "FAILED test_f"},
]


def test_judge_rows_hold_every_bug_answer_with_the_change_but_no_reviewer_in_the_text(tmp_path):
    from reviewbench.second_grader import grade_all

    calls = [_call(SAMPLES[1], "rev-one", "BUG", "x is wrong"), _call(SAMPLES[1], "rev-two", "OK"),
             _call(SAMPLES[0], "rev-one", "BUG", "false alarm")]
    rows = judge_rows(SAMPLES, calls)
    assert len(rows) == 1 and rows[0]["reviewer"] == "rev-one"

    class Judge:
        def review(self, task, code, context=""):
            assert "+ x = 2" in context and "FAILED test_f" in context and "x is wrong" in context
            assert "rev-one" not in task + code + context
            return ReviewResult("PARSE_ERROR", None, "", '{"grade": "right"}', 1.0, 1, 1, 0.0)

    grade_all(rows, Judge(), tmp_path / "g.jsonl", 1.0)
    assert json.loads((tmp_path / "g.jsonl").read_text(encoding="utf-8"))["grade"] == "right"


def test_report_counts_catches_reasons_and_false_alarms_and_lists_flags_on_unchanged_code():
    calls = [_call(SAMPLES[1], "one", "BUG", "x is wrong"), _call(SAMPLES[0], "one", "BUG", "odd | default"),
             _call(SAMPLES[1], "two", "OK"), _call(SAMPLES[0], "two", "OK")]
    grades = {judge_rows(SAMPLES, calls)[0]["id"]: "right"}
    table, text = report(SAMPLES, calls, grades)
    assert table == [{"reviewer": "one", "caught": "1/1", "right": "1/1", "false_alarms": "1/1", "cost": 0.02},
                     {"reviewer": "two", "caught": "0/1", "right": "0/1", "false_alarms": "0/1", "cost": 0.02}]
    assert "odd | default" in text and "+ x = 2" in text and "right reason" in text
    assert report(SAMPLES, calls, None)[0][0]["right"] == "-"  # no judge: not measured, never guessed


def test_command_from_the_bugs_to_the_report_and_resume(repo, tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from reviewbench.__main__ import app
    from reviewbench.reviewers.base import Prompt

    seen = []

    class Fake:
        name, model, concurrency = "fake", "m", 1

        def __init__(self, prompt):
            self.prompt = prompt

        def is_available(self):
            return True, ""

        def review(self, task, code, context=""):
            seen.append(self.prompt.name)
            raw = '{"grade": "partial"}' if self.prompt.name == "grader" else ""
            return ReviewResult("BUG", 1, "looks wrong", raw, 0.1, 1, 1, 0.001)

    monkeypatch.setattr("reviewbench.reviewers.build_reviewer", lambda name, cfg, prompt: Fake(prompt))
    monkeypatch.setattr("reviewbench.__main__.load_config", lambda: {"seed": 1, "reviewers": {"fake": {}}})
    out = tmp_path / "trial"
    args = ["try-repo", str(repo), "--bugs", "2", "--reviewers", "fake", "--judge", "fake", "--out", str(out),
            "--python", sys.executable]
    refused = CliRunner().invoke(app, args, input="n\n")
    assert refused.exit_code == 1 and not out.exists() and seen == []
    r = CliRunner().invoke(app, args + ["--yes"])
    assert r.exit_code == 0, r.output
    assert seen.count("neutral") == 4 and seen.count("grader") == 2
    text = (out / "report.md").read_text(encoding="utf-8")
    assert "| fake | 2/2 | 0/2 | 2/2 | 0.0040 |" in text and "partial reason" in text
    CliRunner().invoke(app, args + ["--yes"])
    assert len(seen) == 6  # nothing is asked twice


def test_evidence_names_the_failing_test_even_after_a_long_error():
    text = _evidence("\n".join(f"E   line {i}" for i in range(50)) + "\nFAILED tests/test_a.py::test_b - assert")
    assert text.startswith("FAILED tests/test_a.py::test_b") and "E   line 0" in text and "line 40" not in text
