import subprocess
import sys

from typer.testing import CliRunner

from reviewbench.__main__ import app
from reviewbench.config import ROOT


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def _text(result):
    """Output as one line: rich wraps at the terminal width, and temp paths are long on some systems."""
    return " ".join(result.output.split())


def _repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "t")
    return repo


def test_install_hook_writes_a_pre_commit_hook_that_runs_review_diff(tmp_path):
    repo = _repo(tmp_path)
    result = CliRunner().invoke(app, ["install-hook", str(repo), "--no-review"])
    assert result.exit_code == 0, result.output
    hook = (repo / ".git/hooks/pre-commit").read_text(encoding="utf-8")
    assert hook.startswith("#!/bin/sh\n")
    assert f"PYTHONPATH={ROOT.as_posix()} " in hook or f"PYTHONPATH='{ROOT.as_posix()}' " in hook
    assert "-P -m reviewbench review-diff --no-record --no-review" in hook
    assert sys.executable.replace(chr(92), "/") in hook


def test_install_hook_refuses_to_overwrite_an_existing_hook(tmp_path):
    repo = _repo(tmp_path)
    (repo / ".git/hooks/pre-commit").write_text("#!/bin/sh\necho mine\n", encoding="utf-8")
    result = CliRunner().invoke(app, ["install-hook", str(repo)])
    assert result.exit_code == 1 and "already has a pre-commit hook" in _text(result)
    assert "echo mine" in (repo / ".git/hooks/pre-commit").read_text(encoding="utf-8")


def test_install_hook_refuses_a_folder_that_is_not_a_git_repository(tmp_path):
    result = CliRunner().invoke(app, ["install-hook", str(tmp_path)])
    assert result.exit_code == 1 and "not a git repository" in _text(result)


def test_the_installed_hook_routes_a_staged_function_on_commit(tmp_path):
    repo = _repo(tmp_path)
    assert CliRunner().invoke(app, ["install-hook", str(repo), "--no-review"]).exit_code == 0
    (repo / "gap.py").write_text("def max_gap(xs):\n    return max(xs[i + 1] - xs[i] for i in range(len(xs) - 2))\n",
                                 encoding="utf-8")
    _git(repo, "add", "gap.py")
    commit = _git(repo, "commit", "-m", "add max_gap")
    assert commit.returncode == 0, commit.stderr
    assert "max_gap" in commit.stdout + commit.stderr  # review-diff's table, printed by the hook


def test_modules_in_the_target_repo_do_not_shadow_the_hook_imports(tmp_path):
    repo = _repo(tmp_path)
    assert CliRunner().invoke(app, ["install-hook", str(repo), "--no-review"]).exit_code == 0
    (repo / "yaml.py").write_text("raise SystemExit('SHADOWED')\n", encoding="utf-8")
    (repo / "gap.py").write_text("def f(xs):\n    return xs[0]\n", encoding="utf-8")
    _git(repo, "add", "yaml.py", "gap.py")
    commit = _git(repo, "commit", "-m", "x")
    assert commit.returncode == 0, commit.stdout + commit.stderr
    assert "SHADOWED" not in commit.stdout + commit.stderr


def test_the_hook_does_not_record_other_repositories_code_into_this_store(tmp_path):
    repo = _repo(tmp_path)
    CliRunner().invoke(app, ["install-hook", str(repo)])
    assert "review-diff --no-record" in (repo / ".git/hooks/pre-commit").read_text(encoding="utf-8")


def test_hook_paths_are_shell_quoted():
    from reviewbench.__main__ import _hook_line

    line = _hook_line("/opt/my $dir/rb", "/opt/py`x`/python", "")
    assert "'/opt/my $dir/rb'" in line and "'/opt/py`x`/python'" in line
