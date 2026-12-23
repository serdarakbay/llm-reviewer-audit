import json

from reviewbench.dataset import Task
from reviewbench.writer import assemble_code, build_natural_samples, extract_code, generate_solutions

PROMPT = 'from typing import List\n\n\ndef total(xs: List[int]) -> int:\n    """Sum of xs."""\n'
TEST = "def check(f):\n    assert f([1, 2]) == 3\n    assert f([]) == 0\n"
TASK = Task("T/0", PROMPT, "    return sum(xs)\n", TEST, "total")


def test_extract_code_prefers_python_fence():
    raw = "Here:\n```python\ndef total(xs):\n    return sum(xs)\n```\nDone."
    assert extract_code(raw) == "def total(xs):\n    return sum(xs)\n"
    assert extract_code("```\ndef f():\n    pass\n```") == "def f():\n    pass\n"
    assert extract_code("def f():\n    pass") == "def f():\n    pass\n"
    assert extract_code("I cannot do that.") is None


def test_assemble_code_adds_missing_prompt_imports():
    code = "def total(xs: List[int]) -> int:\n    return sum(xs)\n"
    out = assemble_code(TASK, code)
    assert out.startswith("from typing import List\n\n") and out.endswith(code)
    already = "from typing import List\n" + code
    assert assemble_code(TASK, already) == already


def test_assemble_code_rejects_wrong_function_name():
    assert assemble_code(TASK, "def summe(xs):\n    return sum(xs)\n") is None


def row(raw):
    return {"task_id": "T/0", "model": "m", "raw": raw, "error": None}


def test_build_natural_samples_labels_pass_and_fail():
    ok = row("```python\ndef total(xs: List[int]) -> int:\n    return sum(xs)\n```")
    bad = row("```python\ndef total(xs: List[int]) -> int:\n    return sum(xs[1:])\n```")
    [s_ok], stats = build_natural_samples([TASK], {"T/0": ok}, timeout_s=10)
    assert not s_ok["is_buggy"] and s_ok["sample_id"] == "T/0#writer_ok" and stats["passed"] == 1
    [s_bad], stats = build_natural_samples([TASK], {"T/0": bad}, timeout_s=10)
    assert s_bad["is_buggy"] and s_bad["bug_type"] == "natural" and s_bad["bug_line"] is None
    assert stats["failed"] == 1


def test_build_natural_samples_skips_unusable_and_missing():
    samples, stats = build_natural_samples([TASK], {"T/0": row("no code here")}, timeout_s=10)
    assert samples == [] and stats["unusable"] == 1
    samples, stats = build_natural_samples([TASK], {}, timeout_s=10)
    assert samples == [] and stats["missing"] == 1


class FakeWriter:
    name, model, concurrency = "claude", "m", 1

    def __init__(self, errors=()):
        self.calls, self.errors = 0, list(errors)

    def write(self, task_prompt):
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return {"raw": "```python\ndef total(xs):\n    return sum(xs)\n```", "latency_s": 1.0, "cost_usd": 0.01}


def test_generate_solutions_caches_and_resumes(tmp_path):
    tasks = [Task(f"T/{i}", PROMPT, "", TEST, "total") for i in range(3)]
    raw = tmp_path / "raw.jsonl"
    w = FakeWriter(errors=[ValueError("bad")])  # first task fails (not retryable)
    cached = generate_solutions(tasks, w, raw, sleep=lambda s: None)
    assert len(cached) == 2 and w.calls == 3
    w2 = FakeWriter()
    cached = generate_solutions(tasks, w2, raw, sleep=lambda s: None)
    assert len(cached) == 3 and w2.calls == 1  # only the failed task is asked again
    rows = [json.loads(line) for line in raw.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 4 and sum(r["error"] is not None for r in rows) == 1


def test_replace_tests_keeps_prompt_and_drops_excluded():
    from reviewbench.dataset import replace_tests

    tasks = [Task("T/0", PROMPT, "", TEST, "total"), Task("T/1", PROMPT, "", TEST, "total"),
             Task("T/2", PROMPT, "", TEST, "total")]
    rows = {"T/0": {"test": "NEW", "entry_point": "total"}, "T/1": {"test": "NEW", "entry_point": "total"}}
    out = replace_tests(tasks, rows, exclude=["T/1"])
    assert [t.task_id for t in out] == ["T/0"]  # T/1 excluded, T/2 unknown to the new suite
    assert out[0].test == "NEW" and out[0].prompt == PROMPT


def test_balance_keeps_all_bugs_and_as_many_correct():
    from reviewbench.writer import balance

    samples = [{"sample_id": f"s{i}", "is_buggy": i < 3} for i in range(10)]
    out = balance(samples, seed=42)
    assert sum(s["is_buggy"] for s in out) == 3 and len(out) == 6
    assert out == balance(samples, seed=42)  # deterministic
    assert [s["sample_id"] for s in out] == sorted((s["sample_id"] for s in out), key=lambda x: int(x[1:]))


def test_mbpp_prompt_and_entry_point():
    import pytest
    from reviewbench.dataset import mbpp_entry_point, mbpp_prompt

    assert mbpp_prompt("Add two numbers.", "assert add(1, 2) == 3") == '"""\nAdd two numbers.\nassert add(1, 2) == 3\n"""\n'
    test = "for i, (inp, exp) in enumerate(zip(inputs, results)):\n    assertion(add(*inp), exp, 0)\n"
    assert mbpp_entry_point(test) == "add"
    with pytest.raises(ValueError):
        mbpp_entry_point("assert add(1, 2) == 3")


def test_assemble_code_for_mbpp_task():
    from reviewbench.dataset import mbpp_prompt

    task = Task("Mbpp/1", mbpp_prompt("Add.", "assert add(1, 2) == 3"), "", "assert add(1, 2) == 3\n", "add")
    code = "def add(a, b):\n    return a + b\n"
    assert assemble_code(task, code) == code  # docstring prompt has no imports to prepend


def test_build_writer_picks_adapter_and_counts_cached_spend(tmp_path):
    from reviewbench.writer import ClaudeWriter, GeminiWriter, build_writer

    raw = tmp_path / "raw.jsonl"
    raw.write_text('{"task_id": "a", "cost_usd": 0.4}\n{"task_id": "b", "cost_usd": 0.35}\n', encoding="utf-8")
    g = build_writer({"adapter": "gemini", "model": "g", "max_cost_usd": 0.7, "prompt": "writer_mbpp_v1"}, raw)
    assert isinstance(g, GeminiWriter) and abs(g.spent_usd - 0.75) < 1e-9
    import pytest
    from reviewbench.writer import BudgetExceeded
    with pytest.raises(BudgetExceeded):
        g.write("task")  # over budget: refuses before any API call
    assert isinstance(build_writer({"model": "c"}, raw), ClaudeWriter)


def test_build_natural_write_only_stops_before_running_any_generated_code(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from reviewbench.__main__ import app
    from reviewbench.dataset import Task

    class Stub:
        name, model, concurrency = "gemini", "stub", 1

        def write(self, prompt):
            return {"raw": "def f():\n    return 1\n", "latency_s": 0.1, "cost_usd": 0.0}

    def never(*a, **k):
        raise AssertionError("--write-only must not run generated code")

    cfg = {"natural_mbpp_lite": {"hf_name": "x", "output": str(tmp_path / "out.jsonl"),
                                 "raw": str(tmp_path / "raw.jsonl"), "writer": {}}}
    monkeypatch.setattr("reviewbench.__main__.load_config", lambda: cfg)
    monkeypatch.setattr("reviewbench.writer.build_writer", lambda *a: Stub())
    monkeypatch.setattr("reviewbench.writer.run_tests", never)
    monkeypatch.setattr("reviewbench.dataset.load_mbppplus",
                        lambda *a: [Task(task_id="Mbpp/1", prompt="p", canonical_solution="", test="", entry_point="f")])
    result = CliRunner().invoke(app, ["build-natural", "--source", "mbpp-lite", "--write-only"])
    assert result.exit_code == 0, result.output
    assert (tmp_path / "raw.jsonl").exists() and not (tmp_path / "out.jsonl").exists()


def test_build_natural_samples_passes_the_container_choice_to_the_tests(monkeypatch):
    from reviewbench.dataset import Task
    from reviewbench.sandbox import RunResult
    from reviewbench.writer import build_natural_samples

    seen = []

    def fake(code, test, entry_point, timeout_s, container):
        seen.append(container)
        return RunResult(True, False, 0, "")

    monkeypatch.setattr("reviewbench.writer.run_tests", fake)
    tasks = [Task(f"Mbpp/{i}", "p", "", "", "f", code_has_prompt=False) for i in range(3)]
    cached = {t.task_id: {"raw": "def f():\n    return 1\n", "model": "m"} for t in tasks}
    samples, stats = build_natural_samples(tasks, cached, 10, container=True)
    assert seen == [True] * 3 and stats["passed"] == 3
    assert [s["task_id"] for s in samples] == ["Mbpp/0", "Mbpp/1", "Mbpp/2"]  # task order kept


def test_extract_code_drops_a_repeated_language_tag():
    # Flash-Lite wrote "```python\npython\ndef ..." twice (Mbpp/77, Mbpp/435): a markup slip, not a code bug.
    assert extract_code("```python\npython\ndef f():\n    return 1\n```") == "def f():\n    return 1\n"


BCB = Task("BigCodeBench/9", 'import csv\nLETTERS = ["a", "b"]\n\ndef helper(x):\n    return x\n\ndef task_func(n):\n    """Doc."""\n',
           "    return LETTERS[n]\n", "", "task_func")


def test_assemble_code_restores_constants_and_helpers_of_a_bigcodebench_prompt():
    code = "import csv\n\ndef task_func(n):\n    return helper(LETTERS[n])\n"
    ns = {}
    exec(assemble_code(BCB, code), ns)
    assert ns["task_func"](1) == "b"
    own = 'LETTERS = ["x", "y"]\n\ndef helper(x):\n    return x * 2\n' + code
    exec(assemble_code(BCB, own), ns)
    assert ns["task_func"](1) == "yy"  # what the writer defined itself is never replaced


def test_ollama_writer_sends_the_writer_prompt_with_the_reviewer_settings(tmp_path, monkeypatch):
    import io

    from reviewbench.writer import build_writer

    sent = {}

    def fake(req, timeout):
        sent.update(json.loads(req.data))
        return io.BytesIO(b'{"message": {"content": "```python\\nx\\n```"}, "prompt_eval_count": 5, "eval_count": 7}')

    monkeypatch.setattr("reviewbench.writer.urllib.request.urlopen", fake)
    w = build_writer({"adapter": "ollama", "model": "q", "url": "http://localhost:11434", "num_predict": 99}, tmp_path / "r")
    row = w.write("TASK TEXT")
    assert (row["raw"], row["input_tokens"], row["output_tokens"], row["cost_usd"]) == ("```python\nx\n```", 5, 7, 0.0)
    assert "TASK TEXT" in sent["messages"][0]["content"] and sent["options"] == {"temperature": 0, "num_predict": 99}
    assert sent["think"] is False


def test_seeded_tasks_keep_the_first_ones_when_the_set_grows():
    from reviewbench.dataset import seeded_tasks

    tasks = [Task(f"T/{i}", "", "", "", "f") for i in range(50)]
    first = [t.task_id for t in seeded_tasks(tasks, 10, 42)]
    assert first == [t.task_id for t in seeded_tasks(tasks, 30, 42)][:10] and first != [f"T/{i}" for i in range(10)]
