"""CLI entry point: python -m reviewbench <command>. Commands are added step by step."""

import sys
from collections import Counter
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from reviewbench.config import ROOT, load_config

app = typer.Typer(no_args_is_help=True)
BENCHMARK = "The benchmark (from a checkout of the repository)"
GRAPH = "With the review graph (from a checkout, see docs/graph.md)"
console = Console()


@app.callback()
def main() -> None:
    """llm-reviewer-audit: measure how well LLMs review LLM-written code."""


@app.command("build-dataset", rich_help_panel=BENCHMARK)
def build_dataset(
    force: bool = typer.Option(False, "--force", help="Overwrite an existing dataset file."),
    version: str = typer.Option("v1", help="v1: HumanEval (config 'dataset'); v2: subtle MBPP+ bugs ('dataset_v2'); "
                                           "v3: BigCodeBench ('dataset_v3')."),
) -> None:
    """Build a paired sample set: canonical solutions + one injected bug per task (output path from config)."""
    from reviewbench.dataset import build_samples, load_bigcodebench, load_humaneval, load_mbppplus, write_jsonl

    if version not in ("v1", "v2", "v3"):
        console.print(f"[red]unknown version {version!r}[/] (v1, v2 or v3)")
        raise typer.Exit(1)
    cfg = load_config()
    dcfg = cfg[{"v1": "dataset", "v2": "dataset_v2", "v3": "dataset_v3"}[version]]
    out = ROOT / dcfg["output"]
    if out.exists() and not force:
        console.print(f"[red]{out} already exists.[/] Use --force to overwrite.")
        raise typer.Exit(1)

    if version == "v1":
        tasks = load_humaneval(cfg)
    elif version == "v2":
        tasks = load_mbppplus(dcfg["hf_name"], dcfg.get("exclude", []))
    else:
        exclude = [f"BigCodeBench/{i}" for i in dcfg.get("exclude_ids", [])]
        tasks = load_bigcodebench(dcfg["hf_name"], dcfg["split"], dcfg.get("extra_libs", []), exclude)
    samples = build_samples(
        tasks,
        n_tasks=dcfg["n_tasks"],
        seed=cfg["seed"],
        timeout_s=dcfg.get("test_timeout_s", cfg["sandbox"]["timeout_s"]),
        max_tries=dcfg["max_mutant_tries"],
        subtle=dcfg.get("subtle", False),
        on_task=lambda tid, op: console.print(f"  {tid:<10} -> {op or 'no usable mutant'}"),
    )
    write_jsonl(samples, out, force=force)

    counts = Counter(s["bug_type"] or "correct" for s in samples)
    table = Table(title=f"{out.relative_to(ROOT)}: {len(samples)} samples")
    table.add_column("bug_type")
    table.add_column("count", justify="right")
    for name, n in sorted(counts.items()):
        table.add_row(name, str(n))
    console.print(table)


@app.command("build-natural", rich_help_panel=BENCHMARK)
def build_natural(
    force: bool = typer.Option(False, "--force", help="Overwrite an existing natural dataset file."),
    limit: int = typer.Option(0, help="Only the first N tasks (0 = all)."),
    source: str = typer.Option("humaneval", help="humaneval (config 'natural'), mbpp ('natural_mbpp') "
                                                  "mbpp-gemini or mbpp-lite (Gemini Flash / Flash-Lite as writer), "
                                                  "bcb-lite or bcb-qwen (BigCodeBench tasks; --container)."),
    write_only: bool = typer.Option(False, "--write-only", help="Only ask the writer (cached in the raw file); do not "
                                    "run the generated code or build the dataset."),
    container: bool = typer.Option(False, "--container", help="Test the generated code in Docker without network "
                                   "(image: docker/sandbox.Dockerfile)."),
) -> None:
    """A writer model solves tasks; failing solutions become natural-bug samples (output path from config)."""
    from reviewbench.dataset import load_bigcodebench, load_humaneval, load_mbppplus, seeded_tasks, verify_canonical, write_jsonl
    from reviewbench.dataset import with_tests_from
    from reviewbench.writer import ClaudeWriter, balance, build_natural_samples, build_writer, generate_solutions

    sections = {"humaneval": "natural", "mbpp": "natural_mbpp", "mbpp-gemini": "natural_mbpp_gemini",
                "mbpp-lite": "natural_mbpp_lite", "bcb-lite": "natural_bcb_lite", "bcb-qwen": "natural_bcb_qwen"}
    if source not in sections:
        console.print(f"[red]unknown source {source!r}[/] ({', '.join(sections)})")
        raise typer.Exit(1)
    cfg = load_config()
    ncfg = cfg[sections[source]]
    out, raw_path = ROOT / ncfg["output"], ROOT / ncfg["raw"]
    if out.exists() and not force:
        console.print(f"[red]{out} already exists.[/] Use --force to overwrite.")
        raise typer.Exit(1)
    writer = build_writer(ncfg["writer"], raw_path)
    if isinstance(writer, ClaudeWriter) and not writer.exe:
        console.print("[red]claude CLI not found.[/]")
        raise typer.Exit(1)
    if hasattr(writer, "is_available") and not writer.is_available()[0]:
        console.print(f"[red]writer not available:[/] {writer.is_available()[1]}")
        raise typer.Exit(1)

    if source.startswith("mbpp"):
        tasks = load_mbppplus(ncfg["hf_name"], ncfg.get("exclude", []))
    elif source.startswith("bcb"):
        d = cfg["dataset_v3"]  # the same usable tasks as samples_v3
        exclude = [f"BigCodeBench/{i}" for i in d["exclude_ids"]]
        tasks = seeded_tasks(load_bigcodebench(d["hf_name"], d["split"], d["extra_libs"], exclude), ncfg["n_tasks"], cfg["seed"])
    else:
        tasks = load_humaneval(cfg)
    if limit:
        tasks = tasks[:limit]

    def show(row: dict) -> None:
        console.print(f"  {row['task_id']:<15} -> {row['error'] or 'ok'} ({row.get('latency_s')}s)")

    console.print(f"writer {writer.model}: {len(tasks)} tasks (cached ones are skipped)")
    cached = generate_solutions(tasks, writer, raw_path, on_done=show)
    if write_only:
        console.print(f"{len(cached)} solutions cached in {raw_path}, "
                      f"${sum(r.get('cost_usd') or 0.0 for r in cached.values()):.4f}; nothing was run")
        return

    # The writer always sees the original HumanEval prompt; only the tests may come from
    # a stricter suite (HumanEval+), which exposes bugs the original tests miss.
    test_tasks = tasks
    if ncfg.get("tests_hf_name"):
        test_tasks = with_tests_from(tasks, ncfg["tests_hf_name"], ncfg.get("exclude", []))
    timeout_s = ncfg.get("test_timeout_s", cfg["sandbox"]["timeout_s"])
    if source.startswith("bcb"):  # verified on Windows so far; a reference that fails here says nothing about the writer
        ok = verify_canonical(test_tasks, timeout_s, container=container)
        dropped = [t for t, r in ok.items() if not r.passed]
        test_tasks = [t for t in test_tasks if ok[t.task_id].passed]
        console.print(f"dropped, the reference solution fails here: {len(dropped)} {dropped}")
    samples, stats = build_natural_samples(test_tasks, cached, timeout_s, container)
    if ncfg.get("balance"):
        samples = balance(samples, cfg["seed"])  # all bugs + as many correct samples, seeded
    write_jsonl(samples, out, force=force)
    tests = ncfg.get("tests_hf_name") or ncfg.get("hf_name") or cfg["dataset"]["hf_name"]
    console.print(f"{out.relative_to(ROOT)}: {len(samples)} samples | {stats} | tests: {tests}")


@app.command("run", rich_help_panel=BENCHMARK)
def run(
    reviewers: str = typer.Option("ollama", help="Comma-separated reviewer names."),
    prompts: str = typer.Option("", help="Comma-separated prompt keys (default: all in config.yaml); \"personas\" = every prompts/personas/*.md."),
    limit: int = typer.Option(0, help="Only the first N samples (0 = all)."),
    run_id: str = typer.Option("", help="Resume/extend this run id (default: new timestamped id)."),
    dataset: Path = typer.Option(None, help="Samples JSONL (default: dataset.output from config)."),
) -> None:
    """Run reviewers on the dataset; one JSON line per call in results/<run_id>/calls.jsonl."""
    from datetime import datetime

    from reviewbench.dataset import read_jsonl
    from reviewbench.reviewers import build_reviewer
    from reviewbench.reviewers.base import Prompt
    from reviewbench.runner import run_reviews

    cfg = load_config()
    samples = read_jsonl(dataset or ROOT / cfg["dataset"]["output"])
    if limit:
        samples = samples[:limit]
    from reviewbench.reviewers.base import persona_keys

    prompt_keys = [p for p in prompts.split(",") if p] or cfg["prompts"]
    # "personas" = every prompts/personas/*.md file (adding a persona = adding one file)
    prompt_keys = [k for p in prompt_keys for k in (persona_keys() if p == "personas" else [p])]

    active = []
    for name in [r.strip() for r in reviewers.split(",") if r.strip()]:
        for key in prompt_keys:
            try:
                reviewer = build_reviewer(name, cfg, Prompt.load(key))
            except KeyError as e:
                console.print(f"[yellow]skip {name}:[/] {e}")
                break
            ok, reason = reviewer.is_available()
            if not ok:
                console.print(f"[yellow]skip {name}:[/] {reason}")
                break
            active.append(reviewer)
    if not active:
        console.print("[red]No reviewer available.[/]")
        raise typer.Exit(1)

    run_id = run_id or datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = ROOT / "results" / run_id
    console.print(f"run {run_id}: {len(samples)} samples x {len(active)} reviewer/prompt pairs "
                  f"= up to {len(samples) * len(active)} calls (finished calls are skipped)")

    def show(r: dict) -> None:
        status = r["error"] or f"{r['verdict']} line={r['reported_line']}"
        truth = f"buggy@{r['bug_line']}" if r["is_buggy"] else "correct"
        console.print(f"  {r['reviewer']}/{r['prompt_name']} {r['sample_id']:<30} {truth:<10} -> {status} "
                      f"({r['latency_s']}s)")

    def quota(name: str, message: str) -> None:
        console.print(f"[red]{name}: quota exhausted, skipping its remaining calls "
                      f"(resume later with --run-id {run_id}).[/] {message}")

    written = run_reviews(samples, active, run_dir, on_call=show, on_quota=quota)
    console.print(f"{len(written)} calls written to {(run_dir / 'calls.jsonl').relative_to(ROOT)}")


def _fmt(rate) -> str:
    """'62.0% [52.1-71.0] (62/100)' for a Rate, '-' if empty."""
    if rate.value is None:
        return "-"
    lo, hi = rate.ci
    return f"{rate.value:.1%} [{lo:.0%}-{hi:.0%}] ({rate.k}/{rate.n})"


@app.command("report", rich_help_panel=BENCHMARK)
def report(
    run_dirs: list[Path] = typer.Argument(..., help="One or more results/<run_id> directories."),
    out: Path = typer.Option(None, help="Output dir for report.md + plots "
                                        "(default: the run dir, or results/report for several)."),
    adjudication: Path = typer.Option(None, help="JSON sample_id -> reviewed class; adds an adjudicated view."),
) -> None:
    """Metrics with Wilson 95% CI in the terminal; report.md, plots and McNemar comparisons on disk."""
    from reviewbench.report import load_calls, write_report
    from reviewbench.scoring import GROUP_KEYS, by_bug_type, group_by, summarize

    calls = load_calls(run_dirs)
    groups = group_by(calls, GROUP_KEYS)
    title = ", ".join(d.name for d in run_dirs)

    t = Table(title=f"{title}: {len(calls)} calls (intervals and all other columns are in report.md)")
    for col in ("reviewer", "prompt", "catch rate", "false alarm", "F1", "cost"):
        t.add_column(col, overflow="fold")
    for (reviewer, model, pname, pver), group in groups.items():
        s = summarize(group)
        catch, alarm = ("-" if r.value is None else f"{r.value:.0%} ({r.k}/{r.n})"
                        for r in (s["catch_rate"], s["false_alarm_rate"]))
        t.add_row(reviewer, f"{pname}_{pver}", catch, alarm, "-" if s["f1"] is None else f"{s['f1']:.3f}",
                  f"${s['cost_usd']:.2f}")
    console.print(t)

    for (reviewer, model, pname, pver), group in groups.items():
        bt = Table(title=f"{reviewer}/{model} {pname}_{pver}: by bug type")
        for col in ("bug_type", "catch rate", "localization"):
            bt.add_column(col)
        for bug_type, m in by_bug_type(group).items():
            bt.add_row(bug_type, _fmt(m["catch_rate"]), _fmt(m["localization"]))
        console.print(bt)

    out_dir = out or (run_dirs[0] if len(run_dirs) == 1 else ROOT / "results" / "report")
    import json

    adj = json.loads(adjudication.read_text(encoding="utf-8")) if adjudication else None
    path = write_report(run_dirs, out_dir, adj)
    console.print(f"wrote {path} (+ rates.png, bug_types.png, cost_f1.png)")


@app.command("figures", rich_help_panel=BENCHMARK)
def figures(
    out: Path = typer.Option(ROOT / "docs" / "img", help="Output dir for the README figures."),
) -> None:
    """README figures (writer x reviewer matrix, persona effect, samples_v3 rates) from results/ and docs/; rerun after new runs."""
    from reviewbench.figures import build_figures

    for path in build_figures(out):
        console.print(f"wrote {path}")


@app.command("compare-runs", rich_help_panel=BENCHMARK)
def compare_runs(
    first: Path = typer.Argument(..., help="results/<run_id> of the first run."),
    second: Path = typer.Argument(..., help="results/<run_id> of the repeat run (same samples)."),
) -> None:
    """Repeatability: verdict agreement of each reviewer/prompt between two runs on the same samples."""
    from reviewbench.report import load_calls
    from reviewbench.scoring import GROUP_KEYS, group_by, run_agreement

    a, b = group_by(load_calls([first]), GROUP_KEYS), group_by(load_calls([second]), GROUP_KEYS)
    t = Table(title=f"{first.name} vs {second.name}: same reviewer, prompt and samples")
    for col in ("reviewer/model", "prompt", "n", "same verdict", "BUG only 1st", "BUG only 2nd", "McNemar p"):
        t.add_column(col)
    for key in a:
        if key not in b:
            continue
        r = run_agreement(a[key], b[key])
        t.add_row(f"{key[0]}/{key[1]}", f"{key[2]}_{key[3]}", str(r["n"]), _fmt(r["agreement"]),
                  str(r["bug_only_first"]), str(r["bug_only_second"]), f"{r['p']:.3g}")
    console.print(t)


@app.command("mutant-sheet", rich_help_panel=BENCHMARK)
def mutant_sheet(
    dataset: Path = typer.Option(None, help="Samples JSONL (default: dataset_v2.output)."),
    out: Path = typer.Option(None, help="Markdown output (default: docs/<dataset name>_sheet.md)."),
) -> None:
    """Review sheet for MBPP+ mutants: task, diff, first failing MBPP+ input (expected vs got)."""
    import difflib
    from concurrent.futures import ThreadPoolExecutor

    from reviewbench.dataset import load_mbppplus, read_jsonl
    from reviewbench.sandbox import first_failure

    cfg = load_config()
    dcfg = cfg["dataset_v2"]
    dataset = dataset or ROOT / dcfg["output"]
    out = out or ROOT / "docs" / f"{dataset.stem}_sheet.md"
    samples = read_jsonl(dataset)
    correct = {s["task_id"]: s for s in samples if not s["is_buggy"]}
    buggy = [s for s in samples if s["is_buggy"]]
    tasks = {t.task_id: t for t in load_mbppplus(dcfg["hf_name"], dcfg.get("exclude", []))}

    def entry(s: dict) -> str:
        diff = difflib.unified_diff(correct[s["task_id"]]["code"].splitlines(), s["code"].splitlines(),
                                    "correct", "mutant", n=1, lineterm="")
        fail = first_failure(s["code"], tasks[s["task_id"]].test, dcfg["test_timeout_s"])
        task = s["task_prompt"].strip().strip('"').strip()
        return (f"### {s['sample_id']} (bug line {s['bug_line']})\n\n{task}\n\n"
                f"```diff\n" + "\n".join(list(diff)[2:]) + f"\n```\n\nFirst failing MBPP+ input:\n\n"
                f"```\n{fail}\n```\n\nclass: \n")

    with ThreadPoolExecutor(max_workers=4) as pool:
        entries = list(pool.map(entry, buggy))
    out.write_text(f"# Review sheet: {dataset.name} ({len(buggy)} mutants)\n\n" + "\n".join(entries),
                   encoding="utf-8")
    console.print(f"wrote {out}")


@app.command("try-repo")
def try_repo(
    repo: Path = typer.Argument(..., exists=True, file_okay=False, help="A Python project with passing tests."),
    reviewers: str = typer.Option("", help="Comma-separated reviewer names (see `ui` or config.yaml)."),
    bugs: int = typer.Option(20, min=1, help="Bugs to inject, at most one per function."),
    judge: str = typer.Option("", help="Reviewer name that grades the reasons; take one of another model family."),
    tests: str = typer.Option("", help="Test command, run in a copy of the project (default: pytest -x)."),
    python: str = typer.Option("", help="Python that runs the tests (default: the project's .venv, else this one)."),
    out: Path = typer.Option(Path("reviewer-trial"), help="Folder for samples, answers and report.md; run again to resume."),
    yes: bool = typer.Option(False, "--yes", help="Do not ask before running changed code and paid calls."),
) -> None:
    """Which reviewer finds bugs in YOUR code, for the right reason? Injects bugs that your tests catch, into a copy."""
    import json
    import tempfile

    from reviewbench.dataset import read_jsonl, write_jsonl
    from reviewbench.repo_bench import build, estimate, judge_rows, repo_python, report, work_copy
    from reviewbench.reviewers import build_reviewer
    from reviewbench.reviewers.base import Prompt
    from reviewbench.runner import run_reviews
    from reviewbench.second_grader import grade_all

    cfg = load_config()

    def ready(name: str, prompt: str):
        try:
            r = build_reviewer(name, cfg, Prompt.load(prompt))
        except KeyError as e:
            console.print(f"[red]{e.args[0]}[/]")
            raise typer.Exit(1)
        ok, why = r.is_available()
        if not ok:
            console.print(f"[red]{name} is not available:[/] {why}")
            raise typer.Exit(1)
        return r

    active = [ready(n.strip(), "neutral_v1") for n in reviewers.split(",") if n.strip()]  # before the slow part
    grader = ready(judge, "grader_v1") if judge else None

    samples_path = out / "samples.jsonl"
    if samples_path.exists():
        samples = read_jsonl(samples_path)
        console.print(f"using the {len(samples) // 2} bugs in {samples_path} (delete the folder to start again)")
    else:
        console.print("This runs your tests many times on a copy of the project with changed code. Tests that write outside "
                      "the project, or call real services, will do so with the changes too. .env files are not copied.")
        if not yes:
            typer.confirm("Continue?", abort=True)
        with tempfile.TemporaryDirectory(prefix="try_repo_", ignore_cleanup_errors=True) as tmp:
            copy = work_copy(repo.resolve(), Path(tmp) / repo.resolve().name)
            try:
                samples = build(copy, bugs, python or repo_python(repo.resolve()), tests or None, cfg["seed"],
                                lambda path, name, op, n: console.print(
                                    f"  {n}/{bugs} {path}::{name}: {op or 'no bug that the tests catch'}", highlight=False))
            except RuntimeError as e:
                console.print(f"[red]{e}[/]", markup=True, highlight=False)
                raise typer.Exit(1)
        if not samples:
            console.print("[red]The tests caught none of the injected bugs, so there is nothing to review.[/]")
            raise typer.Exit(1)
        write_jsonl(samples, samples_path)
    if not active:
        console.print(f"{len(samples) // 2} bugs written to {samples_path}. Add --reviewers to have them reviewed.")
        return

    for r in active:
        usd = estimate(samples, r, cfg["reviewers"][r.name])
        console.print(f"  {r.name}: up to {len(samples)} calls, "
                      + ("price not in config" if usd is None else "free (local)" if usd == 0 else f"about ${usd:.2f}"))
    if grader:
        console.print(f"  {judge} as judge: one call per BUG on a buggy version")
    if not yes:
        typer.confirm("Your functions are sent to these models. Continue?", abort=True)
    run_reviews(samples, active, out, on_call=lambda r: console.print(
        f"  {r['reviewer']} {r['sample_id']}: {r['error'] or r['verdict']}", markup=False, highlight=False),
        on_quota=lambda name, message: console.print(f"[red]{name} stopped:[/] {message}"))

    calls = [json.loads(line) for line in (out / "calls.jsonl").read_text(encoding="utf-8").splitlines()]
    grades = None
    if grader:
        rows, path = judge_rows(samples, calls), out / "grades.jsonl"
        console.print(f"{judge} grades {len(rows)} answers ...")
        grade_all(rows, grader, path, getattr(grader, "max_cost_usd", None) or float("inf"))
        grades = {g["id"]: g["grade"] for g in map(json.loads, path.read_text(encoding="utf-8").splitlines())} \
            if path.exists() else {}
    table, text = report(samples, calls, grades)
    (out / "report.md").write_text(text, encoding="utf-8", newline="\n")
    t = Table(title=f"{len(samples) // 2} injected bugs")
    for col in ("reviewer", "found", "right reason", "false alarms", "cost"):
        t.add_column(col)
    for row in table:
        t.add_row(row["reviewer"], row["caught"], row["right"], row["false_alarms"], f"${row['cost']:.4f}")
    console.print(t)
    console.print(f"every bug and answer: {out / 'report.md'}")


@app.command("ui")
def ui(port: int = typer.Option(8765, help="Port on 127.0.0.1."),
       open_browser: bool = typer.Option(True, "--open/--no-open", help="Open the page in the browser.")) -> None:
    """Compare reviewers, also your own models, on one piece of code in the browser. Keys stay in .env."""
    import webbrowser

    from reviewbench.ui import make_server

    try:
        server = make_server(port)
    except OSError:
        console.print(f"[red]Port {port} is in use.[/] Is the page already open? Otherwise choose another one with --port.")
        raise typer.Exit(1)
    url = f"http://127.0.0.1:{server.server_port}"
    console.print(f"{url}  (only reachable from this computer; Ctrl+C stops it)")
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


@app.command("review")
def review(
    file: Path = typer.Argument(..., exists=True, dir_okay=False, help="Python file to review."),
    reviewer: str = typer.Option("", help="Reviewer name (default: best F1 in review.results)."),
    task: str = typer.Option("", help="What the code should do (default: reviewer infers it from the code)."),
    prompt: str = typer.Option("", help="Prompt key (default: review.prompt in config.yaml)."),
) -> None:
    """Review one file with one reviewer; the default reviewer is chosen from benchmark results."""
    from reviewbench.report import load_calls
    from reviewbench.review import NO_TASK, pick_reviewer, rank_reviewers
    from reviewbench.reviewers import build_reviewer
    from reviewbench.reviewers.base import Prompt

    cfg = load_config()
    rcfg = cfg["review"]
    p = Prompt.load(prompt or rcfg["prompt"])
    key = f"{p.name}_{p.version}"

    if reviewer:
        try:
            chosen = build_reviewer(reviewer, cfg, p)
        except KeyError as e:
            console.print(f"[red]{e.args[0]}[/]")
            raise typer.Exit(1)
        ok, why = chosen.is_available()
        if not ok:
            console.print(f"[red]{reviewer} is not available:[/] {why}")
            raise typer.Exit(1)
        reason = "chosen with --reviewer"
    else:
        built = {}
        for name in cfg["reviewers"]:
            try:
                r = build_reviewer(name, cfg, p)
            except KeyError:
                continue
            ok, why = r.is_available()
            if ok:
                built[name] = r
            else:
                console.print(f"[yellow]skip {name}:[/] {why}")
        dirs = [ROOT / d for d in rcfg["results"] if (ROOT / d / "calls.jsonl").exists()]
        models = {name: c["model"] for name, c in cfg["reviewers"].items()}
        ranking = rank_reviewers(load_calls(dirs), key, models)
        tol = rcfg.get("f1_tolerance", 0.0)
        picked = pick_reviewer(ranking, list(built), rcfg["fallback"], tol)
        rt = Table(title=f"benchmark ranking ({key}, {len(dirs)} runs; cost = API list-price equivalent)")
        for col in ("reviewer/model", "F1", "calls", "$/call", "available"):
            rt.add_column(col)
        for r in ranking:
            rt.add_row(f"{r['reviewer']}/{r['model']}", f"{r['f1']:.3f}", str(r["n"]),
                       f"{r['usd_per_call']:.4f}", "yes" if r["reviewer"] in built else "no")
        console.print(rt)
        if not picked:
            console.print("[red]No reviewer available.[/]")
            raise typer.Exit(1)
        chosen, reason = built[picked[0]], picked[1]

    console.print(f"reviewer {chosen.name}/{chosen.model}, prompt {key} ({reason})")
    _review_and_print(chosen, task or NO_TASK, file.read_text(encoding="utf-8"))


def _review_and_print(chosen, task: str, code: str, context: str = ""):
    """Run one review and print verdict, the reported line, explanation, latency and cost; returns the result."""
    from reviewbench.reviewers.base import PARSE_ERROR

    try:
        result = chosen.review(task, code, context)
    except Exception as e:  # network, quota, CLI failure: report, do not crash with a traceback
        console.print(f"[red]review failed:[/] {type(e).__name__}: {e}")
        raise typer.Exit(1)

    if result.verdict == PARSE_ERROR:
        console.print("[red]PARSE_ERROR[/]: the reviewer did not answer in the expected JSON. Raw response:")
        console.print(result.raw_response, markup=False)
        raise typer.Exit(1)
    color = "red" if result.verdict == "BUG" else "green"
    console.print(f"[bold {color}]{result.verdict}[/]" + (f" at line {result.line}" if result.line else ""))
    lines = code.splitlines()
    if result.line and 1 <= result.line <= len(lines):
        console.print(f"  {result.line} | {lines[result.line - 1]}", markup=False, highlight=False)
    console.print(result.explanation, markup=False)
    cost = f", ${result.cost_usd:.4f}" if result.cost_usd else ""
    console.print(f"[dim]{result.latency_s:.1f}s{cost}[/]")
    return result


def _record(store: Path, rows: list[dict]) -> None:
    """Write reviews to data/feedback.jsonl and the live store (feedback.py), and say how to label each."""
    import relate

    from reviewbench.feedback import append_row, write_rows

    for row in rows:
        append_row(row, ROOT)
    db = relate.connect(str(store))
    try:
        write_rows(db, rows)
    finally:
        db.close()
    for row in rows:
        console.print(f"[dim]recorded {row['path']} as {row['id']}: python -m reviewbench feedback {row['id']} --bug | --ok[/]")


@app.command("feedback", rich_help_panel=GRAPH)
def feedback_cmd(
    review_id: str = typer.Argument(..., help="Id printed after a review (route --review, review-diff)."),
    bug: bool = typer.Option(False, "--bug", help="The code really has a bug."),
    ok: bool = typer.Option(False, "--ok", help="The code is correct."),
    store: Path = typer.Option(ROOT / "reviewbench.rl", help="Relate store from `graph build`."),
) -> None:
    """Label a recorded review; from then on it counts in route and, if a bug, shows in the graph note."""
    import relate

    from reviewbench.feedback import label, read_rows, similar_samples

    if bug == ok:
        console.print("[red]Give exactly one of --bug or --ok.[/]")
        raise typer.Exit(1)
    if not store.exists():
        console.print(f"[red]{store} not found.[/] Run: python -m reviewbench graph build")
        raise typer.Exit(1)
    if not any(r["id"] == review_id for r in read_rows(ROOT)):  # before opening the store: no write at all
        console.print(f"[red]No recorded review with id {review_id}.[/]")
        raise typer.Exit(1)
    db = relate.connect(str(store))
    try:
        row = label(db, review_id, bug, ROOT)
        near = similar_samples(db, review_id)
    finally:
        db.close()
    flagged = row["verdict"] == "BUG"
    outcome = {(True, True): "reviewer was right (bug caught)", (False, False): "reviewer was right (no bug)",
               (True, False): "false alarm", (False, True): "missed bug"}[(flagged, bug)]
    console.print(f"{review_id}: {row['reviewer']} said {row['verdict']}, labeled {'BUG' if bug else 'OK'}: "
                  f"{outcome}. Counts in route from now on.")
    if near:
        table = Table(title="Similar code in the graph (SIMILAR_TO)")
        for col in ("sample", "code", "bug type", "flagged by", "similarity"):
            table.add_column(col)
        for n in near:
            code = n["adjudication"] or ("buggy" if n["is_buggy"] else ("correct" if n["is_buggy"] is False else "unlabeled"))
            table.add_row(n["sample"], code, n["bug_type"] or "", f"{n['flagged']}/{n['reviews']} reviewers",
                          f"{n['score']:.3f}")
        console.print(table)


graph_app = typer.Typer(no_args_is_help=True, help="Graph layer: samples, writers and reviewer calls in Relate.")
app.add_typer(graph_app, name="graph", rich_help_panel=GRAPH)


@graph_app.command("build")
def graph_build(
    out: Path = typer.Option(ROOT / "reviewbench.rl", help="Relate store file (rebuilt from scratch)."),
) -> None:
    """Read data/, results/ and docs/ and write the whole graph to one Relate store."""
    import relate

    from reviewbench.graph import build

    out.unlink(missing_ok=True)  # derived file: always rebuilt from the published data
    db = relate.connect(str(out))
    try:
        counts = build(db)
    finally:
        db.close()
    table = Table(title=f"{out.name}")
    table.add_column("label / type")
    table.add_column("count", justify="right")
    for name, n in counts.items():
        table.add_row(name, str(n))
    console.print(table)


@graph_app.command("insights")
def graph_insights(
    out: Path = typer.Option(ROOT / "docs" / "graph_insights.md", help="Markdown report to write."),
    store: Path = typer.Option(ROOT / "reviewbench.rl", help="Relate store from `graph build`."),
    html_out: Path | None = typer.Option(None, "--html", help="Also write the same insights as one HTML page."),
) -> None:
    """Multi-hop Cypher questions over the graph: real-bug blind spots, writer x reviewer, catch per bug type."""
    import relate

    from reviewbench.insights import html, markdown

    db = relate.connect(str(store), read_only=True)
    try:
        text = markdown(db)
        page = html(db) if html_out else None
    finally:
        db.close()
    out.write_text(text, encoding="utf-8", newline="\n")
    if page:
        html_out.write_text(page, encoding="utf-8", newline="\n")
        console.print(f"[dim]wrote {html_out}[/]")
    console.print(text, markup=False, highlight=False)
    console.print(f"[dim]wrote {out}[/]")


@graph_app.command("site")
def graph_site(
    out: Path = typer.Option(ROOT / "site" / "index.html", help="HTML page to write."),
    store: Path = typer.Option(ROOT / "reviewbench.rl", help="Relate store from `graph build`."),
) -> None:
    """The results page: the finding, three worked cases and every real bug with each reviewer's answer."""
    import relate

    from reviewbench.graph import RIGHT_REASON_DOC
    from reviewbench.site import page

    db = relate.connect(str(store), read_only=True)
    try:
        text = page(db, (ROOT / RIGHT_REASON_DOC).read_text(encoding="utf-8"),
                    (ROOT / "docs" / "example_try_repo.md").read_text(encoding="utf-8"))
    finally:
        db.close()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8", newline="\n")
    console.print(f"wrote {out}")


def _grading_items(store: Path) -> list[dict]:
    import relate

    from reviewbench.graph import RIGHT_REASON_DOC
    from reviewbench.second_grader import items

    db = relate.connect(str(store), read_only=True)
    try:
        return items(db, (ROOT / RIGHT_REASON_DOC).read_text(encoding="utf-8"))
    finally:
        db.close()


@graph_app.command("grade-sheet")
def grade_sheet(
    out: Path = typer.Option(ROOT / "grading" / "sheet.html", help="HTML form to write."),
    store: Path = typer.Option(ROOT / "reviewbench.rl", help="Relate store from `graph build`."),
) -> None:
    """An offline form for a second person to grade the BUG answers without seeing reviewer names or first grades."""
    from reviewbench.second_grader import sheet

    rows = _grading_items(store)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(sheet(rows), encoding="utf-8", newline="\n")
    console.print(f"wrote {out} ({len(rows)} answers)")


@graph_app.command("grade-agreement")
def grade_agreement(
    grades: Path = typer.Argument(..., exists=True, dir_okay=False, help="grades.json downloaded from the form."),
    store: Path = typer.Option(ROOT / "reviewbench.rl", help="Relate store from `graph build`."),
) -> None:
    """How far the second grades agree with the first ones: share, Cohen's kappa and the differences."""
    import json

    from reviewbench.second_grader import agreement

    try:
        a = agreement(_grading_items(store), json.loads(grades.read_text(encoding="utf-8")))
    except ValueError as e:
        console.print(f"[red]{e}[/]")
        raise typer.Exit(1)
    kappa = "-" if a["kappa"] is None else f"{a['kappa']:.2f}"
    console.print(f"same grade: {a['same']} of {a['n']}, Cohen's kappa {kappa}")
    for d in a["different"]:
        console.print(f"  {d['key']} {d['reviewer']}: first {d['grade']}, second {d['second']}", highlight=False)


@graph_app.command("grade-ai")
def grade_ai(
    reviewer: str = typer.Option("gemini-argon", help="Configured model that grades."),
    out: Path = typer.Option(ROOT / "results" / "second-grading-v1" / "grades.jsonl", help="Graded answers (JSONL, resumed)."),
    limit: int = typer.Option(0, help="Only the first N answers (0 = all)."),
    max_cost_usd: float = typer.Option(0.8, help="Start no call once this much is logged."),
    store: Path = typer.Option(ROOT / "reviewbench.rl", help="Relate store from `graph build`."),
) -> None:
    """Paid: another model grades the BUG answers blind (docs/second_grading.md); prints how far it agrees."""
    import json

    from reviewbench.reviewers import build_reviewer
    from reviewbench.reviewers.base import Prompt
    from reviewbench.second_grader import agreement, grade_all, headline

    rows = _grading_items(store)
    grade_all(rows[:limit or None], build_reviewer(reviewer, load_config(), Prompt.load("grader_v1")), out, max_cost_usd)
    logged = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    second = {g["id"]: g["grade"] for g in logged if g["grade"]}
    console.print(f"{len(second)} of {len(rows)} graded, ${sum(g['cost_usd'] for g in logged):.3f}")
    if len(second) < len(rows):
        return
    a, h = agreement(rows, second), headline(rows, second)
    console.print(f"same grade: {a['same']} of {a['n']}, kappa {a['kappa']:.2f}; right / not right: kappa "
                  f"{h['kappa_right']:.2f} [{h['kappa_right_ci'][0]:.2f}, {h['kappa_right_ci'][1]:.2f}]")
    console.print(f"right reasons: strong {h['strong']}, weak {h['weak']}, gap {h['gap']:.0%} "
                  f"[{h['gap_ci'][0]:.0%}, {h['gap_ci'][1]:.0%}]; changes {h['flips']}", markup=False)
    for d in a["different"]:
        console.print(f"  {d['key']} {d['reviewer']}: first {d['grade']}, second {d['second']}", highlight=False)


@graph_app.command("query")
def graph_query(
    query: str | None = typer.Argument(None, help="A name from queries/ (run without it to list them) or raw Cypher."),
    store: Path = typer.Option(ROOT / "reviewbench.rl", help="Relate store from `graph build`."),
) -> None:
    """Run a saved Cypher query (queries/<name>.cypher) or raw Cypher on the store, read-only; prints a table."""
    from reviewbench.queries import available, resolve, run

    if query is None:
        table = Table("query", "what it answers")
        for name, description in available().items():
            table.add_row(name, description)
        console.print(table)
        console.print("[dim]python -m reviewbench graph query <name>  |  or pass raw Cypher in quotes[/]")
        return
    import relate

    db = relate.connect(str(store), read_only=True)
    try:
        rows = run(db, resolve(query))
    except Exception as e:  # Relate's syntax and read-only errors: show them, no traceback
        from rich.markup import escape

        console.print(f"[red]Query failed (the store is opened read-only):[/] {escape(str(e))}", highlight=False)
        raise typer.Exit(1)
    finally:
        db.close()
    if not rows:
        console.print("(no rows)")
        return
    table = Table(*rows[0])
    for r in rows:
        table.add_row(*(str(v) for v in r.values()))
    console.print(table)
    console.print(f"[dim]{len(rows)} rows[/]")


@graph_app.command("context")
def graph_context_cmd(
    samples: Path = typer.Argument(..., exists=True, dir_okay=False, help="Samples JSONL, e.g. data/samples_v2.jsonl."),
    force: bool = typer.Option(False, "--force", help="Overwrite an existing output file."),
    store: Path = typer.Option(ROOT / "reviewbench.rl", help="Relate store from `graph build`."),
) -> None:
    """Write <samples>_graphctx_v1.jsonl: each sample plus the graph note for prompt graphctx_v1."""
    import relate

    from reviewbench.graphctx import add_context

    out = samples.with_name(f"{samples.stem}_graphctx_v1.jsonl")
    if out.exists() and not force:
        console.print(f"[red]{out} already exists.[/] Use --force to overwrite.")
        raise typer.Exit(1)
    db = relate.connect(str(store), read_only=True)
    try:
        rows = add_context(db, samples, out)
    finally:
        db.close()
    empty = sum(not r["context"] for r in rows)
    console.print(f"wrote {out} ({len(rows)} samples, {empty} without context)")


def _hook_line(root: str, python: str, args: str) -> str:
    """The hook's command: this checkout's Python and package by absolute (shell-quoted) path. -P keeps the target
    repository's own top-level files (a yaml.py, say) from shadowing this project's imports."""
    import shlex

    return f"PYTHONPATH={shlex.quote(root)} exec {shlex.quote(python)} -P -m reviewbench review-diff{args}"


@app.command("install-hook", rich_help_panel=GRAPH)
def install_hook(
    repo: Path = typer.Argument(Path("."), help="The git repository whose commits should be reviewed."),
    no_review: bool = typer.Option(False, "--no-review", help="Hook only shows the routed reviewer per function "
                                   "(free; blocks only if a staged .py file does not parse)."),
    context: bool = typer.Option(False, "--context", help="Hook adds the graph note to each prompt."),
) -> None:
    """Install a git pre-commit hook in REPO that runs `review-diff` on the staged changes (bypass: --no-verify)."""
    import subprocess

    found = subprocess.run(["git", "-C", str(repo), "rev-parse", "--git-path", "hooks"], capture_output=True, text=True)
    if found.returncode != 0:
        console.print(f"[red]{repo} is not a git repository[/]")
        raise typer.Exit(1)
    hooks = Path(found.stdout.strip())
    hooks = hooks if hooks.is_absolute() else repo / hooks
    hook = hooks / "pre-commit"
    if hook.exists():
        console.print(f"[red]{repo} already has a pre-commit hook ({hook}); add this line to it yourself:[/]")
    # --no-record: other repositories' code stays out of this checkout's store and data/feedback.jsonl
    line = _hook_line(ROOT.as_posix(), Path(sys.executable).as_posix(),
                      " --no-record" + " --no-review" * no_review + " --context" * context)
    if hook.exists():
        console.print(line, markup=False, highlight=False)
        raise typer.Exit(1)
    hooks.mkdir(parents=True, exist_ok=True)
    hook.write_text("#!/bin/sh\n# review-bench: review each staged Python function with the reviewer the graph picks"
                    " for it.\n# Blocks the commit if a reviewer says BUG or a function could not be"
                    " reviewed; skip once with `git commit --no-verify`.\n"
                    f"{line}\n", encoding="utf-8", newline="\n")
    hook.chmod(0o755)
    console.print(f"installed {hook}" + ("" if no_review else " (each changed function is one paid review call)"))


@app.command("review-diff", rich_help_panel=GRAPH)
def review_diff(
    base: str = typer.Option("", help="Compare the working tree with this ref (default: staged changes, as in a "
                             "pre-commit hook)."),
    no_review: bool = typer.Option(False, "--no-review", help="Only show the routed reviewer per function "
                                   "(free, no API call)."),
    context: bool = typer.Option(False, "--context", help="Add the graph note on similar code to each prompt."),
    max_functions: int = typer.Option(20, help="Refuse to review more changed functions than this (one paid "
                                      "call each)."),
    store: Path = typer.Option(ROOT / "reviewbench.rl", help="Relate store from `graph build`."),
    no_record: bool = typer.Option(False, "--no-record", help="Do not write the reviews into the store (feedback)."),
) -> None:
    """Review every function a git change touches, each with the reviewer the graph picks for it. Exit 1 on a BUG
    or if any function could not be reviewed (no reviewer, an error, an unreadable answer)."""
    import subprocess

    import relate

    from reviewbench.diff import git_changes
    from reviewbench.graphctx import graph_context
    from reviewbench.review import NO_TASK, picked_reviewer
    from reviewbench.reviewers import available_reviewers
    from reviewbench.reviewers.base import PARSE_ERROR
    from reviewbench.route import route

    try:
        changes = git_changes(base or None)
    except subprocess.CalledProcessError as e:
        console.print(f"[red]git failed:[/] {e.stderr.strip()}")
        raise typer.Exit(1)
    except SyntaxError as e:
        console.print(f"[red]a changed file is not valid Python:[/] {e}")
        raise typer.Exit(1)
    if not changes:
        console.print("No changed Python functions" + (f" against {base}." if base else " staged."))
        return
    if not no_review and len(changes) > max_functions:
        console.print(f"[red]{len(changes)} changed functions, more than --max-functions {max_functions}[/] "
                      "(one paid call each). Raise the limit or use --no-review.")
        raise typer.Exit(1)
    cfg = load_config()
    available = None
    if not no_review:
        available, skipped = available_reviewers(cfg)
        for name, why in skipped.items():
            console.print(f"[yellow]skip {name}:[/] {why}")
        n = len(changes)
        console.print(f"{n} changed function{'s' * (n != 1)}: {n} reviewer call{'s' * (n != 1)}")

    table = Table(title="review-diff" + (f" against {base}" if base else " (staged)"))
    for col in ("function", "lines", "reviewer / prompt", "verdict", "line", "explanation"):
        table.add_column(col, overflow="fold")
    from reviewbench.feedback import new_row

    bugs, unreviewed, cost, recorded = 0, 0, 0.0, []
    db = relate.connect(str(store), read_only=True)
    try:
        for ch in changes:
            where = f"{ch.path}:{ch.name}"
            result = route(db, ch.code, min_calls=cfg["route"]["min_calls"], prior_weight=cfg["route"]["prior_weight"],
                           f1_tolerance=cfg["review"].get("f1_tolerance", 0.0), available=available)
            rec = result["recommendation"]
            if not rec:
                table.add_row(where, f"{ch.start}-{ch.end}", "-", "no reviewer", "", "")
                unreviewed += not no_review
                continue
            if no_review:
                table.add_row(where, f"{ch.start}-{ch.end}", f"{rec['reviewer']} / {rec['prompt']}", "", "",
                              rec["reason"])
                continue
            note = graph_context(db, ch.code, exclude_task="") if context else ""
            reviewer, prompt = picked_reviewer(cfg, rec, note)
            try:
                r = reviewer.review(NO_TASK, ch.code, note)
            except Exception as e:  # one failing call should not hide the other functions' results
                table.add_row(where, f"{ch.start}-{ch.end}", f"{reviewer.name} / {prompt.name}", "error", "",
                              f"{type(e).__name__}: {e}")
                unreviewed += 1
                continue
            cost += r.cost_usd or 0.0
            bugs += r.verdict == "BUG"
            unreviewed += r.verdict == PARSE_ERROR
            if r.verdict != PARSE_ERROR:
                recorded.append(new_row(ch.code, "", reviewer.name, reviewer.model, rec["prompt"], r, path=where,
                                        context=bool(note)))
            line = str(ch.start + r.line - 1) if r.line else ""  # the reviewer numbered the function's own lines
            color = {"BUG": "red", "OK": "green"}.get(r.verdict, "yellow")
            table.add_row(where, f"{ch.start}-{ch.end}", f"{reviewer.name} / {prompt.name}",
                          f"[{color}]{r.verdict}[/]", line, r.explanation)
    finally:
        db.close()
    console.print(table)
    if not no_review:
        console.print(f"[dim]{bugs} BUG in {len(changes)} function{'s' * (len(changes) != 1)}, ${cost:.4f}[/]")
    if recorded and not no_record:
        _record(store, recorded)
    if unreviewed:
        console.print(f"[red]{unreviewed} function{'s' * (unreviewed != 1)} not reviewed[/] (see the table), so this is "
                      "not a pass. In a commit hook, `git commit --no-verify` skips the review once.")
    if bugs or unreviewed:
        raise typer.Exit(1)


@app.command("search", rich_help_panel=GRAPH)
def search_cmd(
    query: str = typer.Argument(..., help="Words to find in reviewer explanations (AND/OR allowed; a quoted "
                                "phrase matches adjacent words), e.g. \"off by one\"."),
    reviewer: str = typer.Option(None, help="Only this reviewer (e.g. claude, gemini, ollama)."),
    limit: int = typer.Option(10, help="Reviews to show (the per-reviewer table counts all matches)."),
    as_json: bool = typer.Option(False, "--json", help="Print the result as JSON."),
    store: Path = typer.Option(ROOT / "reviewbench.rl", help="Relate store from `graph build`."),
) -> None:
    """Fulltext search over every reviewer explanation, with who said it, on which bug, and whether it was right."""
    import json

    import relate

    from reviewbench.search import search

    db = relate.connect(str(store), read_only=True)
    try:
        res = search(db, query, reviewer)
    except ValueError as e:
        console.print(f"[red]Bad search query:[/] {e}")
        raise typer.Exit(1)
    finally:
        db.close()
    if as_json:
        print(json.dumps({"hits": res["hits"][:max(limit, 0)], "total_hits": len(res["hits"]),
                          "by_reviewer": res["by_reviewer"]}, indent=2))
        return
    if not res["hits"]:
        console.print("No review explanation matches.")
        return
    said = query if '"' in query else f'"{query}"'  # a phrase query brings its own quotes
    table = Table(title=f"Reviews that say {said}: was the verdict right?")
    for col in ("reviewer", "matches", "right", "wrong", "right %", "unjudged"):
        table.add_column(col, justify="left" if col == "reviewer" else "right")
    for r in res["by_reviewer"]:
        judged = r["right"] + r["wrong"]
        table.add_row(r["reviewer"], str(r["hits"]), str(r["right"]), str(r["wrong"]),
                      f"{r['right'] / judged:.0%}" if judged else "-", str(r["unjudged"]))
    console.print(table)
    hits = Table(title=f"Top {min(limit, len(res['hits']))} of {len(res['hits'])} matches")
    for col in ("reviewer / prompt", "verdict", "code", "bug type", "right", "explanation"):
        hits.add_column(col, overflow="fold")
    for h in res["hits"][:limit]:
        mark = {True: "[green]yes[/]", False: "[red]no[/]", None: "-"}[h["right"]]
        code = h["adjudication"] or ("buggy" if h["is_buggy"] else ("correct" if h["is_buggy"] is False else "unlabeled"))
        hits.add_row(f"{h['reviewer']} / {h['prompt']}", h["verdict"], f"{h['sample']} ({code})",
                     h["bug_type"] or "", mark, h["explanation"])
    console.print(hits)


@app.command("mcp", rich_help_panel=GRAPH)
def mcp_cmd() -> None:
    """MCP server on stdio: recommend_reviewer, similar_bugs, review_code for coding agents (see docs/graph.md)."""
    from reviewbench.mcp_server import main

    main()


@app.command("route-backtest", rich_help_panel=GRAPH)
def route_backtest(
    min_calls: str = typer.Option("10,20,40", help="Comma-separated min_calls values to compare."),
    prior_weights: str = typer.Option("0", help="Comma-separated shrinkage weights (pseudo calls at global rates)."),
    baseline: str = typer.Option(None, help="Compare with this fixed reviewer/prompt, e.g. gemini-argon/neutral, "
                                 "instead of the global pick."),
    adjudicated: bool = typer.Option(False, "--adjudicated", help="Use the reviewed classes instead of the test labels: "
                                     "reference_bug = correct code; arguable and out_of_spec left out."),
    store: Path = typer.Option(ROOT / "reviewbench.rl", help="Relate store from `graph build`."),
) -> None:
    """Leave-one-task-out: route picks vs one global best candidate, scored on each held-out task's real calls."""
    import relate

    from reviewbench.route import backtest

    settings = [(int(m), float(w)) for m in min_calls.split(",") for w in prior_weights.split(",")]
    db = relate.connect(str(store), read_only=True)
    try:
        res = backtest(db, settings, load_config()["review"].get("f1_tolerance", 0.0), baseline, adjudicated)
    except ValueError as e:
        console.print(f"[red]{e}[/]")
        raise typer.Exit(1)
    finally:
        db.close()
    table = Table(title="route backtest: leave-one-task-out; both picks scored on the same samples; global = "
                  + (baseline or "global pick") + (", adjudicated labels" if adjudicated else ""))
    for col in ("setting", "route F1", "global F1", "route catch / FA", "global catch / FA", "buggy/correct",
                "tasks", "picks differ", "route $/call", "global $/call", "p catch", "p FA"):
        table.add_column(col, justify="left" if col == "setting" else "right")
    for (m, w), s in res.items():
        r, g = s["route"], s["global"]
        table.add_row(f"min_calls={m} w={w:g}", f"{r['f1']:.3f}", f"{g['f1']:.3f}",
                      f"{r['catch_rate']:.1%} / {r['false_alarm_rate']:.1%}",
                      f"{g['catch_rate']:.1%} / {g['false_alarm_rate']:.1%}", f"{r['n_buggy']}/{r['n_correct']}",
                      str(r["tasks"]), str(r["differs_from_global"]), f"{r['usd_per_call']:.4f}",
                      f"{g['usd_per_call']:.4f}", f"{s['p_holm']['catch']:.3f}", f"{s['p_holm']['false_alarm']:.3f}")
    console.print(table)
    for (m, w), s in res.items():
        picks = ", ".join(f"{name} on {n}" for name, n in s["global_picks"].items())
        console.print(f"[dim]min_calls={m} w={w:g}: global side = {picks} tasks[/]")
    console.print("[dim]p: exact McNemar on samples with one call per pick (route only vs global only), "
                  "Holm-adjusted over all settings and both metrics.[/]")


@app.command("route", rich_help_panel=GRAPH)
def route_cmd(
    file: Path = typer.Argument(..., exists=True, dir_okay=False, help="Python file to route."),
    k: int = typer.Option(10, help="Similar tasks to show (bug types are counted over these)."),
    as_json: bool = typer.Option(False, "--json", help="Print the result as JSON."),
    do_review: bool = typer.Option(False, "--review", help="Then review the file with the recommended reviewer "
                                   "+ prompt (needs that reviewer's key or CLI; unavailable ones are skipped)."),
    context: bool = typer.Option(False, "--context", help="Show the graph note on similar code; with --review, "
                                 "also add it to the prompt (measured effect: not significant, see docs/graph.md)."),
    task: str = typer.Option("", help="With --review: what the code should do (default: inferred from the code)."),
    html: Path = typer.Option(None, "--html", help="Also write the decision as an interactive graph to this HTML "
                              "file (needs neo4j-viz)."),
    store: Path = typer.Option(ROOT / "reviewbench.rl", help="Relate store from `graph build`."),
) -> None:
    """Recommend a reviewer + prompt for a file from similar benchmark tasks (no API key needed); --review runs it."""
    import json

    import relate

    from reviewbench.graphctx import graph_context
    from reviewbench.review import NO_TASK, picked_reviewer
    from reviewbench.reviewers import available_reviewers
    from reviewbench.route import route

    if as_json and do_review:
        console.print("[red]--json and --review cannot be combined.[/]")
        raise typer.Exit(1)
    if not store.exists():
        console.print(f"[red]{store} not found.[/] Run: python -m reviewbench graph build")
        raise typer.Exit(1)
    cfg = load_config()
    available = None
    if do_review:
        available, skipped = available_reviewers(cfg)
        for name, why in skipped.items():
            console.print(f"[yellow]skip {name}:[/] {why}")
    code = file.read_text(encoding="utf-8")
    db = relate.connect(str(store), read_only=True)
    try:
        result = route(db, code, k_tasks=k, min_calls=cfg["route"]["min_calls"],
                       prior_weight=cfg["route"]["prior_weight"],
                       f1_tolerance=cfg["review"].get("f1_tolerance", 0.0), available=available)
        note = graph_context(db, code, exclude_task="") if context else ""
        if html and result["recommendation"]:
            from reviewbench.viz import route_graph, write_html

            write_html(route_graph(db, file.name, result, code), html)
    except SyntaxError as e:
        console.print(f"[red]{file} is not valid Python:[/] {e}")
        raise typer.Exit(1)
    finally:
        db.close()

    if as_json:
        print(json.dumps({**result, "context": note} if context else result, indent=2))
        return
    rec = result["recommendation"]
    if rec:
        console.print(f"[bold]Recommended:[/] {rec['reviewer']} with prompt {rec['prompt']}  [dim]({rec['reason']})[/]")
    elif do_review:
        console.print("[red]No available reviewer has benchmark results.[/]")
    else:
        console.print("[yellow]No candidate has enough calls on similar tasks.[/]")

    table = Table(title="Candidates on their most similar tasks (top 10; F1 shrunk toward global rates, "
                        "catch and false alarm local)")
    table.add_column("reviewer/prompt", no_wrap=True)
    for col in ("F1 (shrunk)", "catch", "false alarm", "buggy/correct", "tasks", "similarity", "$/call") + (
            ("available",) if available is not None else ()):
        table.add_column(col, justify="right")
    for c in result["candidates"][:10]:
        avail = () if available is None else ("yes" if c["reviewer"].split("/", 1)[0] in available else "no",)
        table.add_row(c["reviewer"], f"{c['f1']:.2f}", f"{c['catch_rate']:.0%}", f"{c['false_alarm_rate']:.0%}",
                      f"{c['n_buggy']}/{c['n_correct']}", str(c["n_tasks"]), f"{c['mean_similarity']:.3f}",
                      f"{c['usd_per_call']:.4f}", *avail)
    console.print(table)
    console.print("[bold]Most similar tasks:[/] " + ", ".join(
        f"{n['task']} ({n['similarity']:.3f})" for n in result["neighbours"]))
    if result["bug_types"]:
        console.print("[bold]Bugs injected into those tasks:[/] " + ", ".join(
            f"{t} {n}" for t, n in result["bug_types"].items()))
    if html:
        console.print(f"[bold]Graph:[/] {html}" if rec else "[yellow]No graph written: no recommendation.[/]")
    if note:
        console.print("[bold]Graph note on similar code:[/]")
        console.print(note, markup=False, highlight=False)
    if not (do_review and rec):
        if do_review:
            raise typer.Exit(1)
        return

    from reviewbench.feedback import new_row

    chosen, p = picked_reviewer(cfg, rec, note)
    console.print(f"\n[bold]Review[/] with {chosen.name}/{chosen.model}, prompt {p.name}_{p.version}")
    result = _review_and_print(chosen, task or NO_TASK, code, note)
    _record(store, [new_row(code, task, chosen.name, chosen.model, rec["prompt"], result, path=file.name,
                            context=bool(note))])


if __name__ == "__main__":
    app()
