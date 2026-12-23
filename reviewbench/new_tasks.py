"""The set of docs/new_tasks_plan.md: real bugs of Qwen on new BigCodeBench tasks, used only if two classers agree.

`python -m reviewbench.new_tasks classify [N]` (paid: Gemini Flash), `build`, `grade` (paid: Gemini Argon, narrow bugs),
`compare` (free: the published numbers from the logged answers and grades).
Input: results/new-tasks-v1/tests.jsonl, one line per solution with its test output.
"""

import ast
import io
import json
import random
import re
import sys
import threading
import tokenize
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from reviewbench.config import ROOT, load_config
from reviewbench.dataset import read_jsonl, write_jsonl
from reviewbench.runner import review_with_retries

RUN = ROOT / "results" / "new-tasks-v1"
ADJUDICATION = ROOT / "docs" / "natural_bcb_qwen_v1_adjudication.json"
DATASET = ROOT / "data" / "natural_bcb_qwen_v1.jsonl"
CLASSES = ("writer_bug", "reference_bug", "arguable")


def strip_comments(code: str) -> str:
    """The code without comments: the writer sometimes discusses its own bug in them. Strings and docstrings stay."""
    lines = code.split("\n")
    try:
        ast.parse(code)
        found = [t.start for t in tokenize.generate_tokens(io.StringIO(code).readline) if t.type == tokenize.COMMENT]
    except (SyntaxError, tokenize.TokenError):
        found = [(i, 0) for i, line in enumerate(lines, 1) if line.lstrip().startswith("#")]
    drop = set()
    for row, col in found:
        lines[row - 1] = lines[row - 1][:col].rstrip()
        if not lines[row - 1]:
            drop.add(row - 1)
    return "\n".join(line for i, line in enumerate(lines) if i not in drop)


def is_narrow(output: str) -> bool:
    """Fewer than half of the task's tests fail."""
    ran = re.search(r"Ran (\d+) test", output)
    failed = sum(map(int, re.findall(r"(?:failures|errors)=(\d+)", output)))
    return bool(ran) and 2 * failed < int(ran.group(1))


def parse_class(raw: str) -> dict | None:
    decoder = json.JSONDecoder()
    for start in (m.start() for m in re.finditer(r"\{", raw or "")):
        try:
            obj, _ = decoder.raw_decode(raw, start)
        except json.JSONDecodeError:
            continue
        name = str(obj.get("class", "")).strip().lower() if isinstance(obj, dict) else ""
        if name in CLASSES:
            return {**obj, "class": name}
    return None


def classify(rows: list[dict], classer, out: Path, max_cost_usd: float) -> None:
    """One class per failing solution not yet in `out`; no call starts once the logged cost has reached the cap."""
    done = read_jsonl(out) if out.exists() else []
    seen, spent, lock = {d["id"] for d in done if d["class"]}, [sum(d["cost_usd"] for d in done)], threading.Lock()

    def one(r: dict) -> None:
        if r["id"] in seen or spent[0] >= max_cost_usd:
            return
        res = review_with_retries(classer, r["prompt"], strip_comments(r["code"]), context=r["output"])
        c = parse_class(res.raw_response) or {}
        with lock:
            spent[0] += res.cost_usd
            with out.open("a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps({"id": r["id"], "class": c.get("class"), "quote": c.get("quote"),
                                    "why_it_fails": c.get("why_it_fails"), "reasoning": c.get("reasoning"),
                                    "raw_response": res.raw_response, "input_tokens": res.input_tokens,
                                    "output_tokens": res.output_tokens, "cost_usd": res.cost_usd},
                                   ensure_ascii=False) + "\n")

    with ThreadPoolExecutor(classer.concurrency) as pool:
        list(pool.map(one, rows))


def samples(rows: list[dict], first: dict[str, str], second: dict[str, str], seed: int, model: str) -> list[dict]:
    """Failures that both classers call a writer bug, and as many passing solutions (seeded)."""
    bugs = [r for r in rows if not r["passed"] and first.get(f"{r['id']}#natural") == second.get(r["id"]) == "writer_bug"]
    passing = [r for r in rows if r["passed"]]
    keep = {r["id"] for r in bugs} | {r["id"] for r in random.Random(seed).sample(passing, min(len(bugs), len(passing)))}
    return [{"sample_id": f"{r['id']}#{'writer_ok' if r['passed'] else 'natural'}", "task_id": r["id"],
             "task_prompt": r["prompt"], "code": strip_comments(r["code"]), "is_buggy": not r["passed"],
             "bug_type": None if r["passed"] else "natural", "bug_line": None, "mutation": None, "writer_model": model}
            for r in rows if r["id"] in keep]


def grading_rows(data: list[dict], calls: list[dict], rows: list[dict], reasons: dict[str, str]) -> list[dict]:
    """The `BUG` answers on narrow bugs, as second_grader.grade_all takes them."""
    import hashlib

    output = {r["id"]: r["output"] for r in rows}
    by_id = {s["sample_id"]: s for s in data if s["is_buggy"] and is_narrow(output[s["task_id"]])}
    out = []
    for c in calls:
        s = by_id.get(c["sample_id"])
        if s and c["verdict"] == "BUG":
            out.append({"id": hashlib.sha256(f"{c['sample_id']}|{c['reviewer']}".encode()).hexdigest()[:12],
                        "key": c["sample_id"], "reviewer": c["reviewer"], "task": s["task_prompt"], "code": s["code"],
                        "line": c["reported_line"], "answer": c["explanation"] or "",
                        "execution": f"the tests of the task fail with this code:\n{output[s['task_id']][-1200:]}",
                        "defect": reasons[s["task_id"]]})
    return sorted(out, key=lambda r: r["id"])


def compare(data: list[dict], calls: list[dict], rows: list[dict], grades: dict[tuple[str, str], str],
            n_boot: int = 10_000) -> dict:
    """The comparisons of the plan. grades: (sample_id, reviewer) -> grade of each `BUG` answer on a narrow bug."""
    from itertools import combinations

    from reviewbench.scoring import holm, mcnemar_exact
    from reviewbench.second_grader import STRONG

    output = {r["id"]: r["output"] for r in rows}
    said = {(c["sample_id"], c["reviewer"]): c["verdict"] == "BUG" for c in calls if not c["error"]}
    reviewers = sorted({c["reviewer"] for c in calls})
    if len(said) != len(data) * len(reviewers):
        raise ValueError(f"{len(data) * len(reviewers) - len(said)} answers are missing")
    narrow = [s["sample_id"] for s in data if s["is_buggy"] and is_narrow(output[s["task_id"]])]
    broad = [s["sample_id"] for s in data if s["is_buggy"] and s["sample_id"] not in narrow]
    good = [s["sample_id"] for s in data if not s["is_buggy"]]
    ungraded = [k for k in ((i, v) for i in narrow for v in reviewers) if said[k] and not grades.get(k)]
    if ungraded:
        raise ValueError(f"{len(ungraded)} answers are not graded")
    right = {k: said[k] and grades[k] == "right" for k in ((i, v) for i in narrow for v in reviewers)}

    pairs = []
    for a, b in combinations(reviewers, 2):
        only_a = sum(right[i, a] and not right[i, b] for i in narrow)
        only_b = sum(right[i, b] and not right[i, a] for i in narrow)
        pairs.append((a, b, only_a, only_b, mcnemar_exact(only_a, only_b)))
    pairs = [(*p, h) for p, h in zip(pairs, holm([p[4] for p in pairs]))]

    def gap(ids: list[str], names: list[str]) -> float | None:
        shares = []
        for strong in (True, False):
            answers = [right[i, v] for i in ids for v in names if (v in STRONG) == strong and said[i, v]]
            if not answers:
                return None
            shares.append(sum(answers) / len(answers))
        return shares[0] - shares[1]

    def with_interval(names: list[str]) -> tuple[float | None, tuple[float, float] | None]:
        rng = random.Random(42)
        draws = sorted(g for g in (gap(rng.choices(narrow, k=len(narrow)), names) for _ in range(n_boot)) if g is not None)
        return gap(narrow, names), (draws[int(0.025 * len(draws))], draws[int(0.975 * len(draws)) - 1]) if draws else None

    (g, ci), (g2, ci2) = with_interval(reviewers), with_interval([v for v in reviewers if v != "ollama"])
    return {"narrow": len(narrow), "right": {v: sum(right[i, v] for i in narrow) for v in reviewers},
            "said_bug": {v: sum(said[i, v] for i in narrow) for v in reviewers}, "pairs": pairs,
            "gap": g, "gap_ci": ci, "gap_without_ollama": g2, "gap_without_ollama_ci": ci2,
            "broad": {v: (sum(said[i, v] for i in broad), len(broad)) for v in reviewers},
            "false_alarms": {v: (sum(said[i, v] for i in good), len(good)) for v in reviewers}}


def main(command: str, limit: int = 0) -> None:
    from reviewbench.reviewers import build_reviewer
    from reviewbench.reviewers.base import Prompt
    from reviewbench.second_grader import grade_all

    cfg, rows = load_config(), read_jsonl(RUN / "tests.jsonl")
    adjudication = json.loads(ADJUDICATION.read_text(encoding="utf-8"))
    if command == "classify":
        failing = [r for r in rows if not r["passed"]]
        classify(failing[:limit or None], build_reviewer("gemini", cfg, Prompt.load("classifier_v1")),
                 RUN / "classes_gemini.jsonl", 0.8)
    elif command == "build":
        second = {c["id"]: c["class"] for c in read_jsonl(RUN / "classes_gemini.jsonl") if c["class"]}
        write_jsonl(samples(rows, adjudication, second, cfg["seed"], cfg["natural_bcb_qwen"]["writer"]["model"]), DATASET)
    elif command == "grade":
        answers = grading_rows(read_jsonl(DATASET), read_jsonl(RUN / "calls.jsonl"), rows, adjudication["_reasons"])
        grade_all(answers[:limit or None], build_reviewer("gemini-argon", cfg, Prompt.load("grader_v1")),
                  RUN / "grades_argon.jsonl", 1.8)
    elif command == "compare":
        data, calls = read_jsonl(DATASET), read_jsonl(RUN / "calls.jsonl")
        answers = {r["id"]: r for r in grading_rows(data, calls, rows, adjudication["_reasons"])}
        for grader in ("argon", "claude"):
            grades = {(answers[g["id"]]["key"], answers[g["id"]]["reviewer"]): g["grade"]
                      for g in read_jsonl(RUN / f"grades_{grader}.jsonl")}
            print(f"grades by {grader}")
            for name, value in compare(data, calls, rows, grades).items():
                print(f"  {name}: {value}")
    else:
        raise SystemExit("classify, build, grade or compare")


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 0)
