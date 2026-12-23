import ast
import json

from reviewbench.new_tasks import classify, is_narrow, parse_class, samples, strip_comments
from reviewbench.reviewers.base import ReviewResult

CODE = 'def f(x):\n    """Doc # not a comment."""\n    # wait, this is wrong\n    y = "#1"  # the bug\n\n    return y\n'


def test_strip_comments_keeps_the_program():
    out = strip_comments(CODE)
    assert "wrong" not in out and "the bug" not in out and "# not a comment" in out and '"#1"' in out
    assert ast.dump(ast.parse(out)) == ast.dump(ast.parse(CODE)) and "\n\n    return y" in out
    broken = "def f(:\n    # note\n    x = 1  # y\n"
    assert strip_comments(broken) == "def f(:\n    x = 1  # y\n"  # does not parse: only whole comment lines


def test_narrow_means_fewer_than_half_of_the_tests_fail():
    assert is_narrow("Ran 5 tests in 0.1s\n\nFAILED (failures=1, errors=1)")
    assert not is_narrow("Ran 4 tests in 0.1s\n\nFAILED (failures=1, errors=1)")
    assert not is_narrow("SyntaxError: invalid syntax")  # nothing ran


def test_parse_class():
    assert parse_class('```json\n{"quote": "a {b}", "class": "Writer_Bug"}\n```')["class"] == "writer_bug"
    assert parse_class('{"class": "maybe"}') is None and parse_class("") is None


def test_classify_is_blind_resumes_and_stops_at_the_cap(tmp_path):
    seen = []

    class Fake:
        concurrency = 1

        def review(self, task, code, context=""):
            seen.append(task + code + context)
            return ReviewResult("PARSE_ERROR", None, "", '{"class": "arguable"}', 1.0, 1, 1, 0.1)

    rows = [{"id": f"B/{i}", "prompt": "TASK", "code": CODE, "output": "FAILED"} for i in range(3)]
    classify(rows, Fake(), tmp_path / "c.jsonl", 0.15)
    assert len(seen) == 2 and "the bug" not in seen[0] and "B/0" not in seen[0]
    classify(rows, Fake(), tmp_path / "c.jsonl", 1)
    assert len(seen) == 3 and len((tmp_path / "c.jsonl").read_text(encoding="utf-8").splitlines()) == 3


def test_samples_need_two_votes_and_are_balanced():
    rows = [{"id": f"B/{i}", "prompt": "T", "code": CODE, "passed": i > 3, "output": ""} for i in range(12)]
    first = {f"B/{i}#natural": "writer_bug" if i < 3 else "arguable" for i in range(4)}
    second = {"B/0": "writer_bug", "B/1": "writer_bug", "B/2": "arguable", "B/3": "writer_bug"}
    out = samples(rows, first, second, seed=42, model="m")
    assert [s["sample_id"] for s in out if s["is_buggy"]] == ["B/0#natural", "B/1#natural"]
    assert sum(not s["is_buggy"] for s in out) == 2 and all("the bug" not in s["code"] for s in out)
    assert out == samples(rows, first, second, seed=42, model="m") and json.dumps(out)


def _world():
    """4 narrow bugs, 1 broad bug, 2 passing solutions; claude names every narrow bug, ollama says BUG but never why."""
    rows = [{"id": f"B/{i}", "output": "Ran 5 tests\nFAILED (failures=1)" if i < 4 else "Ran 2 tests\nFAILED (errors=2)"}
            for i in range(5)] + [{"id": f"B/{i}", "output": ""} for i in (5, 6)]
    data = [{"sample_id": f"B/{i}#x", "task_id": f"B/{i}", "is_buggy": i < 5} for i in range(7)]
    calls = [{"sample_id": s["sample_id"], "reviewer": v, "is_buggy": s["is_buggy"], "error": None,
              "verdict": "BUG" if s["is_buggy"] or v == "ollama" else "OK"} for s in data for v in ("claude", "ollama")]
    grades = {(f"B/{i}#x", v): "right" if v == "claude" else "wrong" for i in range(4) for v in ("claude", "ollama")}
    return data, calls, rows, grades


def test_compare_counts_right_reasons_on_narrow_bugs_only():
    from reviewbench.new_tasks import compare

    r = compare(*_world(), n_boot=200)
    assert r["narrow"] == 4 and r["right"] == {"claude": 4, "ollama": 0} and r["said_bug"] == {"claude": 4, "ollama": 4}
    assert r["broad"] == {"claude": (1, 1), "ollama": (1, 1)} and r["false_alarms"] == {"claude": (0, 2), "ollama": (2, 2)}
    assert r["pairs"] == [("claude", "ollama", 4, 0, 0.125, 0.125)]
    assert r["gap"] == 1.0 and r["gap_ci"] == (1.0, 1.0)
    assert r["gap_without_ollama"] is None  # no weak reviewer is left in this small example


def test_compare_refuses_a_missing_answer_or_grade():
    import pytest

    from reviewbench.new_tasks import compare

    data, calls, rows, grades = _world()
    with pytest.raises(ValueError, match="answers are missing"):
        compare(data, calls[:-1], rows, grades)
    grades.popitem()
    with pytest.raises(ValueError, match="not graded"):
        compare(data, calls, rows, grades)
