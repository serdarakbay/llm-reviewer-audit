"""Natural bugs: a writer model solves HumanEval tasks; failing solutions become buggy samples.

Two stages, so paid/limited writer calls are never repeated:
1. generate_solutions(): one writer call per task, raw outputs appended to a
   cache JSONL (resumable; failed calls are retried on the next run).
2. build_natural_samples(): extract code from the cached outputs, run the
   tests in the sandbox, and turn each solution into a sample.
"""

import ast
import json
import random
import re
import threading
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from reviewbench.config import ROOT
from reviewbench.dataset import Task
from reviewbench.reviewers.base import Prompt
from reviewbench.reviewers.claude import call_claude, claude_command, find_claude_exe, usage_tokens
from reviewbench.runner import is_retryable
from reviewbench.sandbox import run_tests

WRITER_PROMPT = "writer_v1"
_FENCE_RE = re.compile(r"```(?:python|py)?[ \t]*\n(.*?)```", re.DOTALL | re.IGNORECASE)


def extract_code(raw: str) -> str | None:
    """First fenced code block (```python preferred), else the raw text if it looks like code."""
    blocks = _FENCE_RE.findall(raw or "")
    if blocks:
        return re.sub(r"\A\s*python[ \t]*\n", "", blocks[0]).strip("\n") + "\n"  # a repeated language tag
    if re.search(r"^\s*def \w+\s*\(", raw or "", re.MULTILINE):
        return raw.strip("\n") + "\n"
    return None


def assemble_code(task: Task, code: str) -> str | None:
    """Writer code ready for testing, or None if it does not define the entry point.

    Import lines from the HumanEval prompt (e.g. `from typing import List`) that the
    writer left out are prepended, so a missing typing import is not counted as a bug.
    BigCodeBench prompts can also define constants and helpers, which are restored the same way.
    """
    if not re.search(rf"^def {re.escape(task.entry_point)}\s*\(", code, re.MULTILINE):
        return None
    imports = [
        line for line in task.prompt.splitlines()
        if line.startswith(("import ", "from ")) and line not in code
    ]
    helpers = _missing_helpers(task, code) if task.task_id.startswith("BigCodeBench/") else []
    return "\n".join(imports + helpers) + ("\n\n" if imports or helpers else "") + code


def _missing_helpers(task: Task, code: str) -> list[str]:
    """Top-level statements of the prompt (not imports, not the entry point) whose names the code does not define."""
    def names(node) -> set[str]:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            return {node.name}
        return {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}

    try:
        defined = set().union(*(names(n) for n in ast.parse(code).body))
    except SyntaxError:
        return []  # the tests will fail on it anyway
    return [ast.get_source_segment(task.prompt, n) for n in ast.parse(task.prompt).body
            if not isinstance(n, (ast.Import, ast.ImportFrom)) and task.entry_point not in names(n)
            and names(n) and not names(n) & defined]


class ClaudeWriter:
    name = "claude"

    def __init__(self, cfg: dict):
        self.model = cfg["model"]
        self.effort = cfg.get("effort", "low")
        self.timeout_s = cfg.get("timeout_s", 300)
        self.concurrency = int(cfg.get("concurrency", 1))
        self.exe = find_claude_exe(cfg.get("cli_path"))
        self.prompt = cfg.get("prompt", WRITER_PROMPT)
        self.template = (ROOT / "prompts" / f"{self.prompt}.txt").read_text(encoding="utf-8")

    def write(self, task_prompt: str) -> dict:
        text = self.template.replace("{task_prompt}", task_prompt.strip("\n"))
        data, latency = call_claude(claude_command(self.exe, self.model, self.effort), text, self.timeout_s)
        u = data.get("usage", {})
        input_tokens, thinking_tokens = usage_tokens(u)
        return {
            "raw": data.get("result") or "",
            "latency_s": round(latency, 3),
            "input_tokens": input_tokens,
            "output_tokens": u.get("output_tokens"),
            "thinking_tokens": thinking_tokens,
            "cost_usd": data.get("total_cost_usd") or 0.0,
        }


class BudgetExceeded(RuntimeError):
    """Writer spend reached max_cost_usd; not retried (resume after raising the cap)."""


class GeminiWriter:
    """Gemini as writer via google-genai: same settings as the Gemini reviewer (temperature 0, low thinking)."""

    name = "gemini"

    def __init__(self, cfg: dict, spent_usd: float = 0.0):
        from reviewbench.reviewers.gemini import GeminiReviewer

        self.model = cfg["model"]
        self.concurrency = int(cfg.get("concurrency", 1))
        self.prompt = cfg.get("prompt", WRITER_PROMPT)
        self.template = (ROOT / "prompts" / f"{self.prompt}.txt").read_text(encoding="utf-8")
        self.max_cost_usd = cfg.get("max_cost_usd")
        self.spent_usd = spent_usd  # cost already in the raw cache, so the cap holds across resumes
        self._lock = threading.Lock()
        # Reuse the reviewer's client and generation config; only the prompt differs.
        self._gemini = GeminiReviewer(cfg, prompt=None)

    def is_available(self) -> tuple[bool, str]:
        return self._gemini.is_available()

    def write(self, task_prompt: str) -> dict:
        import time

        with self._lock:
            if self.max_cost_usd is not None and self.spent_usd >= self.max_cost_usd:
                raise BudgetExceeded(f"writer budget max_cost_usd={self.max_cost_usd} reached")
        text = self.template.replace("{task_prompt}", task_prompt.strip("\n"))
        start = time.perf_counter()
        resp = self._gemini.client().models.generate_content(
            model=self.model, contents=text, config=self._gemini.config()
        )
        latency = time.perf_counter() - start
        u = resp.usage_metadata
        input_tokens = u.prompt_token_count or 0
        thinking = u.thoughts_token_count or 0
        output_tokens = (u.candidates_token_count or 0) + thinking  # thinking is billed as output
        cost = (input_tokens * self._gemini.price_in + output_tokens * self._gemini.price_out) / 1e6
        with self._lock:
            self.spent_usd += cost
        return {
            "raw": resp.text or "",
            "latency_s": round(latency, 3),
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "thinking_tokens": thinking,
            "cost_usd": cost,
        }


class OllamaWriter:
    """Local model as writer: the Ollama reviewer's settings (temperature 0, thinking off) with the writer prompt."""

    name = "ollama"

    def __init__(self, cfg: dict):
        from reviewbench.reviewers.ollama import OllamaReviewer

        self.prompt = cfg.get("prompt", WRITER_PROMPT)
        name, version = self.prompt.rsplit("_", 1)
        template = (ROOT / "prompts" / f"{self.prompt}.txt").read_text(encoding="utf-8")
        self._ollama = OllamaReviewer(cfg, Prompt(name, version, template))
        self.model, self.concurrency = self._ollama.model, self._ollama.concurrency

    def is_available(self) -> tuple[bool, str]:
        return self._ollama.is_available()

    def write(self, task_prompt: str) -> dict:
        import time

        body = json.dumps(self._ollama.request_body(task_prompt, "")).encode("utf-8")
        req = urllib.request.Request(f"{self._ollama.url}/api/chat", body, {"Content-Type": "application/json"})
        start = time.perf_counter()
        with urllib.request.urlopen(req, timeout=self._ollama.timeout_s) as r:
            data = json.load(r)
        return {"raw": data["message"]["content"], "latency_s": round(time.perf_counter() - start, 3),
                "input_tokens": data.get("prompt_eval_count"), "output_tokens": data.get("eval_count"),
                "thinking_tokens": 0, "cost_usd": 0.0}


def build_writer(cfg: dict, raw_path: Path):
    """ClaudeWriter, OllamaWriter or GeminiWriter from a writer config (`adapter`, default claude)."""
    adapter = cfg.get("adapter", "claude")
    if adapter == "claude":
        return ClaudeWriter(cfg)
    if adapter == "ollama":
        return OllamaWriter(cfg)
    if adapter == "gemini":
        spent = 0.0
        if raw_path.exists():
            with open(raw_path, encoding="utf-8") as f:
                spent = sum(json.loads(line).get("cost_usd") or 0.0 for line in f if line.strip())
        return GeminiWriter(cfg, spent)
    raise KeyError(f"no writer adapter {adapter!r}")


def _cached(raw_path: Path) -> dict[str, dict]:
    """task_id -> successful cached writer row."""
    rows = {}
    if raw_path.exists():
        with open(raw_path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    r = json.loads(line)
                    if r.get("error") is None:
                        rows[r["task_id"]] = r
    return rows


def generate_solutions(
    tasks: list[Task], writer, raw_path: Path, max_retries: int = 5,
    on_done: Callable[[dict], None] | None = None, sleep=None,
) -> dict[str, dict]:
    """Ask the writer for every task not yet cached. Returns task_id -> cached row."""
    import time

    sleep = sleep or time.sleep
    done = _cached(raw_path)
    lock = threading.Lock()
    raw_path.parent.mkdir(parents=True, exist_ok=True)

    with open(raw_path, "a", encoding="utf-8", newline="\n") as out:

        def do(task: Task) -> None:
            row = {"task_id": task.task_id, "writer": writer.name, "model": writer.model,
                   "prompt": getattr(writer, "prompt", WRITER_PROMPT),
                   "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            for attempt in range(max_retries + 1):
                try:
                    row.update(writer.write(task.prompt), error=None)
                    break
                except Exception as e:
                    if attempt == max_retries or not is_retryable(e):
                        row.update(raw=None, error=f"{type(e).__name__}: {e}"[:1000])
                        break
                    sleep(2.0 * 2**attempt + random.uniform(0, 1))
            with lock:
                out.write(json.dumps(row, ensure_ascii=False) + "\n")
                out.flush()
                if row["error"] is None:
                    done[task.task_id] = row
                if on_done:
                    on_done(row)

        todo = [t for t in tasks if t.task_id not in done]
        with ThreadPoolExecutor(max_workers=writer.concurrency) as pool:
            list(pool.map(do, todo))
    return done


def build_natural_samples(tasks: list[Task], cached: dict[str, dict], timeout_s: float,
                          container: bool = False) -> tuple[list[dict], dict]:
    """Test each cached solution (`container`: in Docker without network). Failing -> buggy (bug_type 'natural', bug_line None); passing -> correct."""
    def test(task: Task):
        row = cached.get(task.task_id)
        extracted = extract_code(row["raw"]) if row else None
        code = assemble_code(task, extracted) if extracted else None
        return code, code and run_tests(code, task.test, task.entry_point, timeout_s, container)

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(test, tasks))
    samples, stats = [], {"passed": 0, "failed": 0, "unusable": 0, "missing": 0}
    for task, (code, result) in zip(tasks, results):
        row = cached.get(task.task_id)
        if row is None:
            stats["missing"] += 1
            continue
        if code is None:
            stats["unusable"] += 1  # no code / wrong function name: a writer format failure, not a bug
            continue
        passed = result.passed
        stats["passed" if passed else "failed"] += 1
        samples.append({
            "sample_id": f"{task.task_id}#{'writer_ok' if passed else 'natural'}",
            "task_id": task.task_id,
            "task_prompt": task.prompt,
            "code": code,
            "is_buggy": not passed,
            "bug_type": None if passed else "natural",
            "bug_line": None,  # unknown for natural bugs: localization is not scored
            "mutation": None,
            "writer_model": row["model"],
        })
    return samples, stats


def balance(samples: list[dict], seed: int) -> list[dict]:
    """All buggy samples plus the same number of correct ones, drawn with a fixed seed (order kept)."""
    buggy = [s for s in samples if s["is_buggy"]]
    correct = [s for s in samples if not s["is_buggy"]]
    keep = {s["sample_id"] for s in random.Random(seed).sample(correct, min(len(buggy), len(correct)))}
    return [s for s in samples if s["is_buggy"] or s["sample_id"] in keep]
