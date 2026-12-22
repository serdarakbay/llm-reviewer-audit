import json
import re

import pytest

from reviewbench.second_grader import agreement, items, sheet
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
