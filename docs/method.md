# Method, setup and usage

Back to the [README](../README.md). Result tables: [results.md](results.md). Graph layer: [graph.md](graph.md).

## What is measured

For every reviewer and prompt variant:

| metric | definition |
|---|---|
| catch rate (recall) | buggy samples flagged `BUG` / buggy samples |
| localization | caught bugs whose reported line is within ±1 of the real bug line |
| false-alarm rate | correct samples flagged `BUG` / correct samples |
| precision, F1 | from the above |
| parse-failure rate | answers that are not valid JSON; counted as "not flagged", never as `OK` |
| cost, latency | per call, logged |

Every rate is reported with a **Wilson 95% confidence interval**. Reviewers are compared on the **same
samples** with an **exact McNemar test** (Holm-adjusted across all comparisons in a report). All metrics
are broken down by bug type and by prompt.

## How it works

1. **Dataset** (`data/samples_v1.jsonl`, 200 samples). 100 HumanEval tasks, each giving one
   **correct** sample (the canonical solution, verified against its tests) and one **buggy** sample: a
   single AST mutation of the solution that makes the tests fail. Six mutation operators, balanced:
   `off_by_one`, `comparison_flip`, `arith_op`, `bool_op`, `wrong_return`, `remove_branch`. Mutants that
   still pass the tests (equivalent mutants) are discarded. The edit is spliced into the original source,
   so a buggy sample differs from the correct one only on the bug line. Two more sets are built the same
   way: `samples_v2` (MBPP+; a mutant is kept only if it passes the task's own examples and fails the
   stricter MBPP+ tests, so the bug hides from the example) and `samples_v3` (150 BigCodeBench tasks with
   imports, longer docstrings and numpy/pandas code).
2. **Natural bugs** (`data/natural_plus_v1.jsonl`, `data/natural_mbpp_v1.jsonl`,
   `data/natural_mbpp_gemini_v1.jsonl`, `data/natural_mbpp_lite_v1.jsonl`). Claude (and, for MBPP+, Gemini Flash and
   Flash-Lite) writes solutions to
   HumanEval and MBPP+ tasks; solutions that fail the stricter HumanEval+ / MBPP+ tests become
   buggy samples, passing ones correct samples (for MBPP+, as many as there are bugs). This is the
   realistic "review the model's code" setting. Failing solutions are reviewed by an AI assistant (Claude),
   not a person, because a failing test is not always a bug in the solution.
3. **Reviewers** see only the task description and the line-numbered code — never the tests or the bug
   type — and answer `{"verdict": "BUG"|"OK", "line": int|null, "explanation": str}`. Two main prompts:
   `neutral_v1` ("is it correct?") and `adversarial_v1` ("this code may contain a bug, try hard to find it");
   also `edgecases_v1` and persona system prompts (`prompts/personas/*.md`) on some sets.
4. **Runner** logs one JSON line per call to `results/<run_id>/calls.jsonl`, resumes interrupted runs
   without repeating finished calls, retries transient errors with backoff, and stops a reviewer that hits
   a quota or its budget cap.
5. **Sandbox:** all generated or mutated code runs in a separate Python process with a timeout, never
   in the main process.

| reviewer | model (see `config.yaml`) | access |
|---|---|---|
| `ollama` | `qwen3.5:9b`, local, thinking off | free |
| `gemini` | `gemini-3.8-flash`, thinking `low` | paid API (prepaid credits, budget cap) |
| `gemini-lite` | `gemini-3.5-flash-lite`, thinking `minimal` (same adapter as `gemini`) | paid API |
| `gemini-argon` | `gemini-4-argon`, thinking `low` (same adapter as `gemini`) | paid API |
| `claude` | `claude-sonnet-5-5` via `claude -p`, effort `low` | Claude subscription |

## Setup (Windows, PowerShell)

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

If PowerShell refuses `Activate.ps1` ("running scripts is disabled on this system"), allow scripts for this
window only and run it again: `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`.

Optional, per reviewer:
- **ollama:** install Ollama and run `ollama pull qwen3.5:9b`.
- **gemini:** put `GEMINI_API_KEY=...` in `.env` (gitignored).
- **claude:** the `claude` CLI, signed in.

A reviewer whose auth is missing is skipped with a message.

These commands need no API key and rebuild published results:

```powershell
python -m reviewbench graph query right_reason     # the main table of the README
python -m reviewbench report results\samples-v2 --out results\smoke-report   # a result table from the logged calls
```

## Usage

```powershell
python -m pytest -q
python -m reviewbench build-dataset                      # -> data/samples_v1.jsonl (refuses to overwrite without --force)
python -m reviewbench build-dataset --version v2         # -> data/samples_v2.jsonl (subtle MBPP+ mutants)
python -m reviewbench build-dataset --version v3         # -> data/samples_v3.jsonl (BigCodeBench, needs faker + pyfakefs)
python -m reviewbench build-natural                      # -> data/natural_plus_v1.jsonl (Claude as writer, HumanEval+ tests)
python -m reviewbench build-natural --source mbpp        # -> data/natural_mbpp_v1.jsonl (MBPP+ tasks and tests, balanced)
python -m reviewbench build-natural --source mbpp-gemini # -> data/natural_mbpp_gemini_v1.jsonl (Gemini Flash as writer)
python -m reviewbench build-natural --source mbpp-lite   # Gemini Flash-Lite as writer (--write-only: do not run its code yet)
python -m reviewbench run --reviewers ollama --limit 5   # smoke run
python -m reviewbench run --reviewers ollama,gemini,claude --run-id my-run
python -m reviewbench run --reviewers claude --dataset data/natural_plus_v1.jsonl --run-id natural
python -m reviewbench report results/my-run              # terminal table + report.md + plots
python -m reviewbench report results/natural-mbpp-v1 --adjudication docs/natural_mbpp_v1_adjudication.json
python -m reviewbench figures                            # README figures: writer x reviewer, persona effect, samples_v3
python -m reviewbench compare-runs results/samples-v2 results/samples-v2-repeat   # repeatability
```

Re-running `run` with the same `--run-id` continues where it stopped.

### Measuring your own model

A model added in the `ui` page works in every command. You can also add it under `reviewers:` in
`config.yaml`:

```yaml
  my-model:
    adapter: openai                     # or ollama, gemini
    url: https://api.openai.com/v1
    model: <model id>
    api_key_env: OPENAI_API_KEY         # the variable in .env; leave out for a local server
    usd_per_mtok_input: 0               # set both prices to log the cost and to make max_cost_usd work
    usd_per_mtok_output: 0
    max_cost_usd: 1.0
```

```powershell
python -m reviewbench run --reviewers my-model --prompts neutral_v1 --limit 5 --run-id my-run   # 5 calls first
python -m reviewbench run --reviewers my-model --prompts neutral_v1 --run-id my-run             # then all 200
python -m reviewbench report results\my-run
```

This gives catch rate, localization, false alarms and cost. Whether the *reason* is right still has to be judged by
hand.

### Reviewing your own code

```powershell
python -m reviewbench review path\to\file.py
python -m reviewbench review path\to\file.py --reviewer gemini --task "Return the median of a non-empty list"
```

`review` sends one whole file (numbered lines) and prints the verdict, the reported line and the
explanation. Without `--reviewer` it prints the benchmark ranking (F1 and cost per call in the runs listed
under `review.results` in `config.yaml`, counting only calls with the same prompt, `neutral_v1` by default,
and the model now in config). Reviewers within `review.f1_tolerance` (0.02) of the best F1 count as tied,
and the cheapest per call among the available ones is used; if no results match, it uses the
`review.fallback` order. Cost per call is the logged API list-price equivalent, so a price change after
the runs is not reflected (Argon was logged at its introductory price, half the current one). Without
`--task` the reviewer is told to infer the intent from the code. One reviewer, one verdict, one line:
a file with several bugs gets only the first one the reviewer reports.

## Known limitations

- Injected bugs are small and synthetic; HumanEval functions are short.
- HumanEval may be in the models' training data.
- Few prompt variants: neutral and adversarial for every reviewer, an edge-case prompt and 7 personas
  for some. Results can depend on prompt wording; the personas are other people's texts, used as written.
- Persona stage 2 does not cover every reviewer and set: Argon ran two personas on `samples_v2`,
  the natural-bug sets were reviewed with personas by Claude, Qwen and Flash-Lite only
  (API credit; see [Persona results](results.md#persona-results-role-prompts-from-popular-claude-code-agents)).
- Small samples (92–300 per set); see the confidence intervals next to every rate.
- "Correct" means "passes the dataset's tests" (HumanEval, MBPP+, BigCodeBench). Some reference solutions
  disagree with their task text, so some false alarms are real findings (see the review documents).
- Reviewers do not run under identical settings: thinking cannot be fully turned off for Gemini or
  Claude (each uses its lowest level, logged per call), and `claude -p` has no temperature control.
- Natural bugs have no known bug line, so localization is not scored for them.
- Test labels for natural bugs are noisy: of 53 failing Claude solutions (7 HumanEval+, 46 MBPP+), only
  12 are clear Claude bugs on review; of 60 failing Gemini solutions, 10. MBPP tasks are one
  sentence plus one example, so many expected behaviours are never stated. The classes and the
  right-reason grades are the judgement of an AI assistant (Claude), which is also one of the reviewers; no person has
  checked them.
- Real natural bugs are few (10 per writer on MBPP+, 2 on HumanEval+), so the writer × reviewer and
  right-reason findings are counts, not rates with tight intervals.
- `samples_v3` (BigCodeBench) uses only tasks that need the standard library, numpy and pandas, and its
  canonical solutions were verified on Windows only (48 of 515 excluded here; another OS would exclude a
  different set). Its bugs are injected mutations, not model-written; only the 15 false alarms shared by
  the three strong reviewers were checked one by one, by the same assistant.
- Three writers: Claude Sonnet 5.5, Gemini 3.8 Flash and the weaker Gemini 3.5 Flash-Lite. The Flash-Lite set
  was added later and is not in the
  review graph, so `route`, `graph insights` and the results page do not use it.

## Project layout

```
reviewbench/
  dataset.py    HumanEval, MBPP+ and BigCodeBench loading, canonical verification, build-dataset
  mutate.py     AST mutation operators
  sandbox.py    run code + tests in a subprocess with a timeout
  writer.py     natural bugs: Claude or Gemini as writer
  reviewers/    base.py (interface, prompts, parsing), ollama.py, gemini.py, claude.py, openai_compat.py
  runner.py     resume, retries, per-reviewer concurrency, budget cap, JSONL logging
  scoring.py    metrics, Wilson CI, McNemar, Holm
  report.py     report.md + plots
  figures.py    cross-run README figures (writer x reviewer, persona effect, samples_v3)
  review.py     review command: rank reviewers by benchmark F1, pick the best available
  graph.py      graph build: data, runs and review grades into the Relate store, code embedding
  route.py      route command and its leave-one-task-out backtest
  graphctx.py   graph context notes for prompt graphctx_v1 (incl. team-confirmed bugs)
  viz.py        route --html: the route decision as an interactive graph
  diff.py       review-diff: the functions a git change touches
  feedback.py   reviews recorded into the graph, labeled by `feedback`
  search.py     search: fulltext over reviewer explanations, joined to the graph
  relate_ext.py `relate run reviewbench`: graph build through Relate's extension mount (MCP client)
  insights.py   graph insights: real-bug blind spots, writer x reviewer, catch per bug type
  site.py       graph site: the results page site/index.html, every number from the store
  repo_bench.py  try-repo: inject bugs into a copy of a project, review them, judge the reasons
  second_grader.py  graph grade-ai / grade-sheet / grade-agreement: blind second grading of the reasons, Cohen's kappa
  ui.py, ui.html  ui: compare reviewers on one piece of code in the browser (127.0.0.1 only)
  queries.py    graph query: saved Cypher files in queries/, or raw Cypher, read-only
  mcp_server.py MCP server: recommend_reviewer, similar_bugs, search_reviews, review_code
examples/       max_gap.py: an off-by-one example for route
queries/        saved Cypher queries for `graph query` (one .cypher file each)
reviewbench.rl  the Relate store (single file, rebuilt by `graph build`)
relate-extension/  Relate extension package: extension.json + reviewbench.cmd (`relate run reviewbench`)
prompts/        neutral_v1, adversarial_v1, edgecases_v1, graphctx_v1, writer_v1, writer_mbpp_v1
  personas/     7 persona system prompts (MIT, sources in each file header) + LICENSES.md
docs/           results.md (full result tables), review documents (adjudication, right-reason grading), images
config.yaml     models, prices, budgets, concurrency
tests/          pytest
```

