"""`try-repo`: which reviewer can be trusted on YOUR code?

1. Copy the repository and run its tests, which must pass.
2. Put one small bug at a time into a function of the copy (mutate.py) and keep it if the tests then fail.
3. Every reviewer reviews the original and the buggy version of each function (runner.py).
4. A judge model that knows the injected change grades whether each `BUG` on a buggy version names it (second_grader.py).
"""

import ast
import difflib
import hashlib
import os
import random
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from reviewbench.dataset import OP_PRIORITY
from reviewbench.diff import _functions
from reviewbench.mutate import Mutant, find_mutants
from reviewbench.review import NO_TASK
from reviewbench.sandbox import _kill_tree

# Not copied: version control, environments, caches and secrets (a changed program should not hold real keys).
SKIP = shutil.ignore_patterns(".git", ".venv", "venv", "env", "node_modules", "__pycache__", ".tox", ".nox", ".*_cache",
                              ".env", ".env.*", "*.pyc")
MAX_TRIES = 4  # bugs tried per function before moving on
# Without the second sentence reviewers report helpers as "not defined".
INTRO = NO_TASK + ("\n\nThe code is one function of a larger project. Everything it calls exists and is imported or defined "
                   "elsewhere, also when it is not shown here.")


def work_copy(repo: Path, dest: Path) -> Path:
    return Path(shutil.copytree(repo, dest, ignore=SKIP, ignore_dangling_symlinks=True))


def repo_python(repo: Path) -> str:
    """The repository's own environment if it has one, else the Python that runs this tool."""
    for p in (".venv/Scripts/python.exe", ".venv/bin/python", "venv/Scripts/python.exe", "venv/bin/python"):
        if (repo / p).exists():
            return str(repo / p)
    return sys.executable


def run_tests(copy: Path, python: str, command: str | None, timeout_s: float) -> tuple[int | None, str]:
    """(exit code, output) of the tests in the copy; exit code None = stopped after timeout_s."""
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1",  # stale .pyc files would hide a change
           # Before site-packages, so an editable install of the original does not win over the copy.
           "PYTHONPATH": os.pathsep.join([str(copy), str(copy / "src"), os.environ.get("PYTHONPATH", "")])}
    proc = subprocess.Popen(command or [python, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider"], cwd=copy, env=env,
                            shell=command is not None, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, encoding="utf-8", errors="replace",
                            start_new_session=sys.platform != "win32")
    try:
        out, _ = proc.communicate(timeout=timeout_s)
        return proc.returncode, out
    except subprocess.TimeoutExpired:
        _kill_tree(proc)
        try:
            proc.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            pass
        return None, ""


def _is_test(path: Path) -> bool:
    return any(p in ("tests", "test") for p in path.parts[:-1]) or bool(
        re.fullmatch(r"test_.*|.*_test|conftest|setup", path.stem))


def targets(repo: Path) -> list[tuple[str, str]]:
    """(file, function) for every top-level function and method outside the tests."""
    found = []
    for folder, dirs, files in os.walk(repo):
        dirs[:] = sorted(set(dirs) - SKIP(folder, dirs))
        for name in sorted(files):
            path = Path(folder, name).relative_to(repo)
            if path.suffix != ".py" or _is_test(path):
                continue
            try:
                tree = ast.parse((repo / path).read_text(encoding="utf-8"))
            except (SyntaxError, UnicodeDecodeError):
                continue
            found += [(path.as_posix(), fn) for fn, _ in _functions(tree)]
    return found


def _span(source: str, name: str) -> tuple[int, int]:
    node = next(n for fn, n in _functions(ast.parse(source)) if fn == name)
    return min([node.lineno] + [d.lineno for d in node.decorator_list]), node.end_lineno


def _code(source: str, span: tuple[int, int]) -> str:
    """The function's lines. A method keeps its indentation, so line numbers and strings stay exact."""
    return "\n".join(source.splitlines()[span[0] - 1:span[1]]) + "\n"


def context_of(source: str, name: str) -> str:
    """What the function uses from its own file: imports, constants, and signatures with the first docstring line."""
    tree, cls = ast.parse(source), name.rpartition(".")[0]
    node = next(n for fn, n in _functions(tree) if fn == name)
    used = {n.id for n in ast.walk(node) if isinstance(n, ast.Name)} | \
           {n.attr for n in ast.walk(node) if isinstance(n, ast.Attribute)}

    def signature(fn, indent="") -> str:
        doc = (ast.get_docstring(fn) or "").split("\n")[0]
        args = f"def {fn.name}({ast.unparse(fn.args)})" + (f" -> {ast.unparse(fn.returns)}" if fn.returns else "")
        return indent + args + (f"  # {doc}" if doc else "")

    lines = []
    for n in tree.body:
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            if used & {(a.asname or a.name).split(".")[0] for a in n.names}:
                lines.append(ast.unparse(n))
        elif isinstance(n, (ast.Assign, ast.AnnAssign)):
            text = ast.get_source_segment(source, n)
            names = {t.id for t in ast.walk(n) if isinstance(t, ast.Name) and isinstance(t.ctx, ast.Store)}
            if used & names:
                lines.append(text if len(text) < 300 else text[:300] + " ...")
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if n is not node and n.name in used:
                lines.append(signature(n))
        elif isinstance(n, ast.ClassDef) and (n.name == cls or n.name in used):
            lines.append(f"class {n.name}:" + (f"  # {ast.get_docstring(n).splitlines()[0]}" if ast.get_docstring(n) else ""))
            lines += [signature(m, "    ") for m in n.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))
                      and m is not node and (m.name in used or m.name == "__init__")]
    return "\n".join(lines)


def _mutants(source: str, span: tuple[int, int], operator: str) -> list[Mutant]:
    return [m for m in find_mutants(source, operator, min_line=span[0] - 1) if m.bug_line <= span[1]]


def _evidence(output: str) -> str:
    """The failing test and its error from the test output. The test's name first: the error can be long (always in CI)."""
    lines = output.splitlines()
    lines = [x for x in lines if x.startswith("FAILED")] + [x for x in lines if x.startswith("E  ")]
    return "\n".join(lines[:6])[:900] or output.strip()[-600:]


def build(copy: Path, n_bugs: int, python: str, command: str | None, seed: int = 42, on_step=None) -> list[dict]:
    """Up to n_bugs pairs (original, buggy version), at most one bug per function, bug types balanced."""
    start = time.perf_counter()
    code, out = run_tests(copy, python, command, 900)
    if code != 0:
        raise RuntimeError("The tests must pass before bugs are added. "
                           + ("They ran longer than 15 minutes." if code is None else f"Exit code {code}:\n{out[-1500:]}"))
    timeout_s = 10 + 3 * (time.perf_counter() - start)
    rng, counts, samples = random.Random(seed), {op: 0 for op in OP_PRIORITY}, []
    order = targets(copy)
    rng.shuffle(order)
    for path, name in order:
        if len(samples) >= 2 * n_bugs:
            break
        file = copy / path
        raw = file.read_bytes()
        source = raw.decode("utf-8").replace("\r\n", "\n")
        span, tries, bug = _span(source, name), 0, None
        for op in sorted(OP_PRIORITY, key=lambda o: (counts[o], OP_PRIORITY.index(o))):
            found = _mutants(source, span, op)
            for m in rng.sample(found, min(2, len(found))):
                if tries >= MAX_TRIES or bug:
                    break
                tries += 1
                try:
                    file.write_text(m.code, encoding="utf-8", newline="\n")
                    exit_code, out = run_tests(copy, python, command, timeout_s)
                finally:
                    file.write_bytes(raw)
                # pytest: 1 = tests failed; other codes mean that nothing was tested (e.g. an import error)
                if exit_code == 1 or (command and exit_code not in (0, None)):
                    bug = m, _evidence(out)
        if on_step:
            on_step(path, name, bug and bug[0].operator, len(samples) // 2 + bool(bug))
        if not bug:
            continue
        m, evidence = bug
        counts[m.operator] += 1
        good, bad = _code(source, span), _code(m.code, _span(m.code, name))
        change = [x for x in difflib.ndiff(good.splitlines(), bad.splitlines()) if x[:1] in "+-"]
        context = context_of(source, name)
        base = {"task_id": f"{path}::{name}",
                "task_prompt": INTRO + (f"\n\nWhat the function uses from its own file:\n{context}" if context else "")}
        samples += [
            {**base, "sample_id": f"{path}::{name}#correct", "code": good, "is_buggy": False, "bug_type": None,
             "bug_line": None, "mutation": None, "evidence": None},
            {**base, "sample_id": f"{path}::{name}#{m.operator}", "code": bad, "is_buggy": True, "bug_type": m.operator,
             "bug_line": m.bug_line - span[0] + 1, "mutation": "\n".join(change), "evidence": evidence}]
    return samples


def judge_rows(samples: list[dict], calls: list[dict]) -> list[dict]:
    """The `BUG` answers on buggy versions, as second_grader.grade_all takes them. The id hides the reviewer."""
    by_id = {s["sample_id"]: s for s in samples}
    rows = []
    for c in calls:
        s = by_id.get(c["sample_id"])
        if s and s["is_buggy"] and c["verdict"] == "BUG":
            rows.append({"id": hashlib.sha256(f"{s['sample_id']}|{c['reviewer']}".encode()).hexdigest()[:12],
                         "key": s["sample_id"], "reviewer": c["reviewer"], "task": s["task_prompt"], "code": s["code"],
                         "line": c["reported_line"], "answer": c["explanation"] or "",
                         "execution": f"the project's tests pass with the original and fail with this code:\n{s['evidence']}",
                         "defect": f"this change to the original code caused it (- original, + this code):\n{s['mutation']}"})
    return sorted(rows, key=lambda r: r["id"])


def report(samples: list[dict], calls: list[dict], grades: dict[str, str] | None) -> tuple[list[dict], str]:
    """(one table row per reviewer, Markdown report). grades None = no judge ran: reasons are shown as not measured."""
    ids = {(r["key"], r["reviewer"]): r["id"] for r in judge_rows(samples, calls)}
    by = {(c["sample_id"], c["reviewer"]): c for c in calls if not c["error"]}
    table = []
    for v in sorted({c["reviewer"] for c in calls}):
        bad = [by[s["sample_id"], v] for s in samples if s["is_buggy"] and (s["sample_id"], v) in by]
        good = [by[s["sample_id"], v] for s in samples if not s["is_buggy"] and (s["sample_id"], v) in by]
        right = sum((grades or {}).get(ids.get((c["sample_id"], v))) == "right" for c in bad)
        table.append({"reviewer": v, "caught": f"{sum(c['verdict'] == 'BUG' for c in bad)}/{len(bad)}",
                      "right": "-" if grades is None else f"{right}/{len(bad)}",
                      "false_alarms": f"{sum(c['verdict'] == 'BUG' for c in good)}/{len(good)}",
                      "cost": round(sum(c["cost_usd"] or 0 for c in calls if c["reviewer"] == v), 4)})
    n = sum(s["is_buggy"] for s in samples)
    out = ["# Reviewers on this repository", "",
           f"{n} functions, each reviewed once as it is and once with one injected bug that the tests catch.", "",
           "| reviewer | said BUG on a bug | right reason | said BUG on unchanged code | cost (USD) |", "|---|---|---|---|---|"]
    out += [f"| {t['reviewer']} | {t['caught']} | {t['right']} | {t['false_alarms']} | {t['cost']:.4f} |" for t in table]
    out += ["", f"Read these as counts: with {n} bugs only large differences mean anything. Injected bugs are easier to find than "
            "real ones. \"Right reason\" is the grade of an AI judge that knows the injected change"
            + (" (no judge ran, so it was not measured)." if grades is None else "; the answers are below, so check a few.")]
    flags = [(s, c) for s in samples if not s["is_buggy"] for c in calls
             if c["sample_id"] == s["sample_id"] and c["verdict"] == "BUG"]
    out += ["", f"## Flags on your unchanged code ({len(flags)})", "",
            "False alarms if the code is right. Some may be real bugs that your tests miss."]
    out += [f"- `{s['task_id']}`, {c['reviewer']}" + (f", line {c['reported_line']} of the function" if c["reported_line"] else "")
            + f": {c['explanation']}" for s, c in flags]
    out += ["", "## Injected bugs and answers"]
    for s in (s for s in samples if s["is_buggy"]):
        out += ["", f"### `{s['task_id']}` ({s['bug_type']})", "", "```diff", s["mutation"], "```", ""]
        for v in sorted({c["reviewer"] for c in calls}):
            c = by.get((s["sample_id"], v))
            if c:
                grade = (grades or {}).get(ids.get((s["sample_id"], v)))
                said = c["verdict"] + (f", {grade} reason" if c["verdict"] == "BUG" and grade else "")
                out.append(f"- **{v}** {said}" + (f": {c['explanation']}" if c["verdict"] == "BUG" else ""))
    return table, "\n".join(out) + "\n"


def estimate(samples: list[dict], reviewer, rcfg: dict) -> float | None:
    """Rough cost in USD: 4 characters per token and 400 output tokens per answer. None if the price is not configured."""
    if rcfg.get("adapter") == "ollama" or reviewer.name == "ollama":
        return 0.0
    if not rcfg.get("usd_per_mtok_input"):
        return None
    tokens = sum(len(reviewer.prompt.render(s["task_prompt"], s["code"])) for s in samples) / 4
    return (tokens * rcfg["usd_per_mtok_input"] + 400 * len(samples) * rcfg["usd_per_mtok_output"]) / 1e6
