from reviewbench.site import bug_rows, defects, page
from tests.test_insights import _graph


def test_defects_reads_the_defect_column_per_dataset():
    text = ("## Cases\n| sample | defect | Claude n |\n|---|---|---|\n| Mbpp/16 | regex `a` | R |\n"
            "## Gemini as writer (x)\n| sample | defect | Claude n |\n|---|---|---|\n| Mbpp/16 | other | . |\n")
    assert defects(text) == {"natural_mbpp_v1:Mbpp/16#natural": "regex `a`",
                             "natural_mbpp_gemini_v1:Mbpp/16#natural": "other"}


def test_bug_rows_give_every_answer_with_its_grade(tmp_path):
    rows = {r["sample"]: r for r in bug_rows(_graph(tmp_path))}
    assert rows["Mbpp/16#natural"]["answers"]["ollama"]["grade"] == "right"
    assert rows["Mbpp/17#natural"]["answers"]["ollama"]["grade"] == "missed"  # said OK
    assert rows["Mbpp/17#natural"]["answers"]["gemini"]["grade"] == "wrong"


def test_page_is_self_contained_and_escapes_model_text(tmp_path):
    db = _graph(tmp_path)
    db.execute("MATCH ()-[r:REVIEWED]->(s:Sample {sample_id: 'Mbpp/16#natural'}) SET r.explanation = '<script>x</script>'")
    out = page(db, "")
    assert out.startswith("<!DOCTYPE html>") and out.count('<details class="bug"') == 2
    assert "<script" not in out and "&lt;script&gt;x" in out
    assert "1 of the 2 bugs" in out  # named by no reviewer
