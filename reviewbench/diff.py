"""`review-diff`: the functions a git diff touches, each routed through the graph and reviewed on its own.

The benchmark measured reviewers on single functions and the graph's similarity is between functions, so a change
is split into the functions it touches: top-level functions and methods (a nested function goes with the one that
contains it).
"""

import ast
import re
import subprocess
import textwrap
from dataclasses import dataclass
from pathlib import Path

HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


@dataclass
class Changed:
    path: str
    name: str      # "f" or "Class.method"
    start: int     # first line in the file (decorators included)
    end: int
    code: str      # dedented source of the function


def changed_lines(diff: str) -> dict[str, set[int]]:
    """{path: new-side line numbers touched} from a `git diff -U0` text. A pure deletion marks the line after it."""
    out: dict[str, set[int]] = {}
    path = None
    for line in diff.splitlines():
        if line.startswith("+++ "):
            path = line[6:].rstrip("\t") if line.startswith("+++ b/") else None  # "+++ /dev/null": file deleted
            if path:
                out.setdefault(path, set())
        elif path and (m := HUNK.match(line)):
            start, count = int(m.group(1)), int(m.group(2) or 1)
            out[path].update(range(start, start + count) if count else {max(start, 1)})
    return out


def _functions(tree: ast.Module):
    """(qualified name, node) for top-level functions and methods of top-level classes."""
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield node.name, node
        elif isinstance(node, ast.ClassDef):
            for sub in node.body:
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    yield f"{node.name}.{sub.name}", sub


def changed_functions(path: str, source: str, lines: set[int]) -> list[Changed]:
    """Functions of `source` that contain at least one of `lines`."""
    src = source.splitlines()
    found = []
    for name, node in _functions(ast.parse(source)):
        start = min([node.lineno] + [d.lineno for d in node.decorator_list])
        if any(start <= n <= node.end_lineno for n in lines):
            code = textwrap.dedent("\n".join(src[start - 1:node.end_lineno])) + "\n"
            found.append(Changed(path, name, start, node.end_lineno, code))
    return found


def git_changes(base: str | None, repo: str = ".") -> list[Changed]:
    """Changed functions in staged changes (base None, the pre-commit view: staged file contents) or in the working
    tree against `base` (working-tree file contents)."""
    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8",
                              check=True).stdout

    top = Path(git("rev-parse", "--show-toplevel").strip())
    cmd = ["-c", "core.quotepath=false", "diff", "-U0", "--no-color", "--diff-filter=ACMR"] + (["--cached"] if base is None else [base]) + \
          ["--", "*.py"]
    out = []
    for path, lines in changed_lines(git(*cmd)).items():  # diff paths are relative to the repository root
        source = git("show", f":{path}") if base is None else (top / path).read_text(encoding="utf-8")
        out += changed_functions(path, source, lines)
    return out
