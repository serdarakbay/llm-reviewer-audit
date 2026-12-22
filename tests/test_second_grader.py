import json
import re

import pytest

from reviewbench.config import ROOT
from reviewbench.reviewers.base import Prompt, ReviewResult
from reviewbench.sandbox import run_program
from reviewbench.second_grader import agreement, evidence, grade_all, headline, items, parse_grade, sheet
from tests.test_insights import _graph


def test_sheet_shows_every_bug_answer_without_reviewer_or_first_grade(tmp_path):
    db = _graph(tmp_path)
    db.execute("MATCH ()-[r:REVIEWED]->(s:Sample {sample_id: 'Mbpp/16#natural'}) SET r.explanation = '</script><b>x'")
    rows = items(db, "")
    assert rows == items(db, "") and {r["grade"] for r in rows} <= {"right", "partial", "wrong"}
    out = sheet(rows)
    data = json.loads(re.search(r'<script type="application/json" id="data">(.*?)</script>', out, re.S).group(1))
    assert len(data) == len(rows) and all(set(d) == {"id", "task", "code", "defect", "line", "answer"} for d in data)
    assert "ollama" not in out and "gemini" not in out.lower()


def test_agreement_is_cohens_kappa_with_the_disagreements():
    rows = [{"id": str(i), "grade": g, "reviewer": "r", "key": "k"} for i, g in enumerate("right right wrong wrong".split())]
    second = {"0": "right", "1": "wrong", "2": "wrong", "3": "wrong"}
    a = agreement(rows, second)
    assert (a["n"], a["same"], a["kappa"]) == (4, 3, pytest.approx(0.5))  # po .75, pe .5
    assert [d["id"] for d in a["different"]] == ["1"]
    with pytest.raises(ValueError, match="missing"):
        agreement(rows, {"0": "right"})


@pytest.mark.parametrize("key", evidence())
def test_each_failing_input_really_gives_the_stated_output(key):
    dataset, sample_id = key.split(":", 1)
    lines = (ROOT / "data" / f"{dataset}.jsonl").read_text(encoding="utf-8").splitlines()
    code = next(s["code"] for s in map(json.loads, lines) if s["sample_id"] == sample_id)
    e = evidence()[key]
    check = (f"\ntry:\n    out = repr({e['call']})\nexcept Exception as x:\n    out = type(x).__name__\n"
             f"assert out == {e['actual']!r}, out\n")
    r = run_program(code + check)
    assert r.passed, r.stderr


ROW = {"id": "a", "key": "natural_mbpp_v1:Mbpp/16#natural", "reviewer": "ollama", "grade": "wrong", "task": "TASK",
       "code": "x = 1", "defect": "DEFECT", "line": 3, "answer": "ANSWER"}


class FakeGrader:
    def __init__(self, raw, cost=0.1):
        self.raw, self.cost, self.contexts = raw, cost, []

    def review(self, task, code, context=""):
        self.contexts.append(context)
        return ReviewResult("PARSE_ERROR", None, "", self.raw, 1.0, 10, 20, self.cost)


def test_parse_grade_takes_only_a_valid_grade():
    assert parse_grade('```json\n{"reasoning": "r", "grade": "Partial"}\n```')["grade"] == "partial"
    assert parse_grade('{"grade": "good"}') is None and parse_grade("no json") is None


def test_grade_all_is_blind_resumes_and_stops_at_the_cap(tmp_path):
    rows, out = [{**ROW, "id": i} for i in "abc"], tmp_path / "g.jsonl"
    g = FakeGrader('{"grade": "right", "note_ok": true}')
    grade_all(rows, g, out, max_cost_usd=0.15)
    assert len(g.contexts) == 2  # the third call would start above the cap
    text = g.contexts[0]
    assert "text_lowercase_underscore('a_b_c_d')" in text and "DEFECT" in text and "Line 3: ANSWER" in text
    assert "ollama" not in text and "Mbpp" not in text and "first" not in text
    grade_all(rows, g, out, max_cost_usd=1)
    assert len(g.contexts) == 3 and len(out.read_text(encoding="utf-8").splitlines()) == 3
    grade_all([{**ROW, "id": "d"}], FakeGrader("nonsense"), out, max_cost_usd=1)
    assert json.loads(out.read_text(encoding="utf-8").splitlines()[-1])["grade"] is None


def test_headline_compares_strong_and_weak_reviewers_by_task():
    rows = [{**ROW, "id": str(i), "key": f"natural_mbpp_v1:Mbpp/{i % 4}#natural", "reviewer": r, "grade": g}
            for i, (r, g) in enumerate([("claude", "right"), ("gemini", "right"), ("ollama", "wrong"), ("ollama", "right")] * 3)]
    h = headline(rows, {r["id"]: r["grade"] for r in rows})
    assert h["strong"] == (6, 6) and h["weak"] == (3, 6) and h["gap"] == 0.5
    assert h["kappa_right"] == 1 and h["gap_ci"][0] <= 0.5 <= h["gap_ci"][1] and h["flips"] == {"pro_gemini": 0, "pro_claude": 0}
    second = {r["id"]: "wrong" if r["reviewer"] == "claude" else r["grade"] for r in rows}
    assert headline(rows, second)["flips"] == {"pro_gemini": 3, "pro_claude": 0}


def test_grader_prompt_has_every_slot():
    assert all(s in Prompt.load("grader_v1").template for s in ("{task_prompt}", "{code}", "{context}"))
