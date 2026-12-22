import json

from typer.testing import CliRunner

from reviewbench.__main__ import app


def test_report_table_fits_an_80_column_terminal(tmp_path, monkeypatch):
    run = tmp_path / "r"
    run.mkdir()
    base = {"run_id": "r", "task_id": "T", "bug_type": "off_by_one", "bug_line": 1, "reviewer": "gemini-lite",
            "model": "gemini-3.5-flash-lite", "prompt_name": "adversarial", "prompt_version": "v1", "reported_line": 1,
            "explanation": "", "latency_s": 1.0, "input_tokens": 1, "output_tokens": 1, "cost_usd": 0.01, "error": None}
    rows = [{**base, "sample_id": f"s{i}", "is_buggy": i % 2 == 0, "verdict": "BUG"} for i in range(4)]
    (run / "calls.jsonl").write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
    monkeypatch.setattr("reviewbench.__main__.console.width", 80, raising=False)
    out = CliRunner().invoke(app, ["report", str(run)], env={"COLUMNS": "80"}).output
    assert "gemini-lite" in out and "adversarial_v1" in out and "false alarm" in out and "…" not in out
