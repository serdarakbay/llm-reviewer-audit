"""review-diff must never look clean when a function was not reviewed: the pre-commit hook relies on its exit code."""

import subprocess

import pytest
from typer.testing import CliRunner

from reviewbench.__main__ import app
from reviewbench.reviewers.base import Prompt, ReviewResult


@pytest.fixture
def staged(tmp_path, monkeypatch):
    """Current folder = a git repository with one staged function."""
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "gap.py").write_text("def first(xs):\n    return xs[0]\n", encoding="utf-8")
    subprocess.run(["git", "add", "gap.py"], cwd=tmp_path, check=True)
    monkeypatch.chdir(tmp_path)


def _review_with(monkeypatch, review, available=("claude",)):
    """Run review-diff with a stand-in reviewer (no paid call); routing uses the committed store."""
    class Stub:
        name, model = "claude", "stub"

    Stub.review = staticmethod(lambda task, code, note="": review())
    monkeypatch.setattr("reviewbench.reviewers.available_reviewers",
                        lambda cfg: (list(available), {} if available else {"claude": "claude CLI not found"}))
    monkeypatch.setattr("reviewbench.review.picked_reviewer", lambda cfg, rec, note="": (Stub(), Prompt("neutral", "v1", "")))
    return CliRunner().invoke(app, ["review-diff", "--no-record"])


def _verdict(verdict):
    return lambda: ReviewResult(verdict, None, "", "", 0.1)


def test_ok_verdict_passes(staged, monkeypatch):
    result = _review_with(monkeypatch, _verdict("OK"))
    assert result.exit_code == 0, result.output
    assert "not reviewed" not in result.output


def test_a_reviewer_that_raises_fails(staged, monkeypatch):
    def boom():
        raise RuntimeError("quota")

    result = _review_with(monkeypatch, boom)
    assert result.exit_code == 1 and "1 function not reviewed" in result.output


def test_a_parse_error_fails(staged, monkeypatch):
    result = _review_with(monkeypatch, _verdict("PARSE_ERROR"))
    assert result.exit_code == 1 and "1 function not reviewed" in result.output


def test_no_available_reviewer_fails(staged, monkeypatch):
    result = _review_with(monkeypatch, _verdict("OK"), available=())
    assert result.exit_code == 1 and "1 function not reviewed" in result.output


def test_no_review_stays_free_and_passes(staged, monkeypatch):
    def never(cfg):
        raise AssertionError("--no-review must not look for reviewers")

    monkeypatch.setattr("reviewbench.reviewers.available_reviewers", never)
    result = CliRunner().invoke(app, ["review-diff", "--no-review"])
    assert result.exit_code == 0, result.output
