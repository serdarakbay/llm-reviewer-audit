# review-bench

**[Demo video (2 min)](https://youtu.be/s-okHGpPD0M) · [Devpost](https://devpost.com/software/review-bench)**

**Which LLM should review this code?** review-bench graded 15,283 reviews by 5 LLMs (Claude, three Gemini
models, a local Qwen) on 1,009 code samples (injected bugs, model-written code and correct code), and stores every
review in a Relate graph. For new code, the graph finds similar past code and recommends a reviewer from what happened
there, and it remembers the bugs your team confirms. In the backtest this routing did **not** beat always using one
good reviewer ([details](#route-which-reviewer-for-this-code)).

![route: max_gap.py (orange) linked by vector similarity to its most similar benchmark tasks (purple); the recommended reviewer's verdicts on their samples, green when right and red when wrong](docs/img/route_graph.png)

## Overview

**Use case.** Coding agents and developers ask a second LLM to review code, but nobody knows which reviewer
to trust for which kind of code. A cheap model raises false alarms on correct code; a strong one costs more
(Gemini Flash-Lite $0.0003 per review here, Claude Sonnet $0.007–0.011). review-bench measured that (the
benchmark below), and the graph turns those measurements into a decision for code the benchmark never saw:
`route` picks a reviewer + prompt, `review-diff` reviews each function a git change touches with its own pick,
`search` finds what reviewers said before (and whether they were right), `graph insights` shows the blind spots
no reviewer covers, `graph query` runs saved Cypher questions without the Relate CLI, the MCP server gives the same to coding agents, and `feedback` lets the team confirm or
reject each review so the graph grows with use.

**How it uses Relate.**
- **Mode: single file** (`reviewbench.rl`, committed, about 20 MB). The graph is derived from the published
  `data/`, `results/` and `docs/` and rebuilt by one command in about 2 seconds; one file can be committed, inspected
  without building anything, and copied as a unit. In-memory would vanish with the process; a directory store
  adds nothing for one writer. Opened from Python, embedded (`import relate`), no server, no API key.
- **What the graph models:** `(:Writer)-[:WROTE]->(:Sample)-[:SOLVES]->(:Task)`, `(:Sample)-[:HAS_BUG]->(:BugType)`,
  `(:Reviewer)-[:REVIEWED {verdict, reported_line, line_hit, right_reason, cost_usd, ...}]->(:Sample)`,
  `(:Sample)-[:SIMILAR_TO {score}]->(:Sample)`, a vector index on a structural code embedding of every Sample and
  a fulltext index on every review's explanation (details in [Graph layer](#graph-layer-relate)).
- **Relate features used:** single-file store; embedded Python API; vector index + `db.index.vector.queryNodes`
  in the same Cypher query as the graph hops (`route`), and per node inside one query to store the k-nearest
  neighbours as `SIMILAR_TO` edges; fulltext index on relationships + `db.index.fulltext.queryRelationships`
  joined to graph hops (`search`); `UNION` (`--html`); `UNWIND` batch writes (`graph build`); `MERGE` + live
  writes into the store after a review (feedback); `read_only` connections for every read; `relate.viz` +
  `neo4j-viz` for the interactive HTML graph; `relate serve` for Relate's own MCP surface and for Bolt access;
  a command-kind extension (`relate run reviewbench`) that builds the same graph through Relate's extension
  mount and its `update_schema` / `write_cypher` / `read_cypher` tools.

**Setup and run** (Windows PowerShell; Python 3.11+; no API key needed for the first result):

```powershell
py -3.11 -m venv .venv; .venv\Scripts\Activate.ps1; pip install -r requirements.txt
python -m reviewbench route examples\max_gap.py                        # recommendation, candidates, similar tasks
python -m reviewbench route examples\max_gap.py --html graph.html      # the decision as an interactive graph
```

Then, with a reviewer available (see [Paid LLMs](#paid-llms-and-keys)):

```powershell
python -m reviewbench route examples\max_gap.py --review               # review with the recommended reviewer
python -m reviewbench feedback <id> --bug                              # confirm it; the graph remembers
python -m reviewbench route examples\max_gap.py --context              # the note now lists your confirmed bug
```

**Where the data lives:** `reviewbench.rl` in the repository root (the Relate store; `python -m reviewbench
graph build` rebuilds it from `data/`, `results/` and `docs/`). Reviews you run are added to that file and to
`data/feedback.jsonl` (gitignored); `git checkout reviewbench.rl` and deleting that file return to the
published store.

Claude Code (Anthropic) was used as a coding assistant throughout; every number in this README comes from the runs in
`results/`.

---

A benchmark that measures **how well LLMs review code written by another (or the same) LLM**.

Many "second opinion" tools ask a second model to review the first model's code. This project measures how good
that second opinion is: it gives reviewers code with injected bugs, model-written code that fails its tests, and
code that passes them, and scores what they say. For model-written code a failing test is not proof of a bug, so
those samples were also checked by hand.

**Research question:** is a different-model reviewer better than a same-model reviewer, and can a free
local model replace a paid one?

![writer x reviewer: real bugs flagged and right reasons](docs/img/writer_reviewer_matrix.png)

## Key findings

1. **No same-model effect detected.** Claude Sonnet 5.5 and Gemini 3.8 Flash each wrote solutions to the same 377
   MBPP+ tasks. Claude finds 4 of its own 10 real bugs for the right reason and 5 of Gemini's; Gemini Flash
   finds 3 of Claude's and 3 of its own. With only 10 real bugs per writer, this cannot rule an effect out.
2. **The free local model does not replace the paid ones.** Qwen 3.5 9B catches about as many bugs, but
   flags 12–79% of correct code depending on the set (significantly more than Claude, Gemini Flash and
   Argon on the synthetic sets and on Claude's MBPP+ code under the neutral prompt) and names the actual
   defect in only 3 of its 14 `BUG` verdicts on real Claude bugs and 2 of its 7 on real Gemini bugs.
3. **Strong reviewers hit a ceiling on injected bugs** (100% on HumanEval mutants, 91–97% on subtle MBPP+
   mutants, 99% on longer BigCodeBench code), and Claude, Gemini Flash and Gemini Argon are statistically
   indistinguishable on catches. False alarms
   are what separate reviewers, and many of them are real defects in the reference solutions (11 of the 12
   most-flagged MBPP+ references).
4. **Failing tests are a poor label for model-written code.** Of 46 failing Claude solutions and 60
   failing Gemini solutions, only 10 each are real writer bugs on manual review; the rest are oracle bugs
   or behaviour the one-sentence task never states. Strong reviewers flag 4–6 of each writer's 10 real bugs.
5. **Prompt tricks do not help reliably.** An adversarial prompt, a "list edge cases first" prompt and 7
   role prompts (personas) from popular Claude Code agent collections gave no reviewer a clear improvement.
   The one significant gain in catches (Claude with a QA persona on Gemini's code, by test labels) also flagged
   more code that is not buggy; on the real bugs it was 6 right reasons instead of 5 of 10. And The Agency's code reviewer makes Flash-Lite flag more correct code on all four sets
   where it was tested (significant on two).
6. **Two reviewers are not significantly better than the better one**, and verdicts are not fully
   repeatable (3–10% flip between identical runs), so differences of a few samples are noise.
7. **Cost:** Gemini Flash costs $0.0014–0.0022 per review here, Argon $0.0055 at today's price on the
   longer BigCodeBench code, Claude $0.007–0.011 at API list price; Flash-Lite is 4–7× cheaper than Flash
   but raises more false alarms on every set (28–55% vs Flash's 13–45% on the synthetic sets).

## Results at a glance

Neutral prompt. Synthetic sets: F1 and false-alarm rate. Model-written code (MBPP+ solutions that fail
the tests): real bugs flagged **for the right reason** out of the 10 confirmed per writer (+ partial),
and the false-alarm rate on that writer's passing code. Details, intervals and tests are in
[docs/results.md](docs/results.md).

| reviewer | HumanEval mutants (`samples_v1`) | subtle MBPP+ mutants (`samples_v2`) | BigCodeBench mutants (`samples_v3`) | Claude-written code | Gemini-written code | cost per call (`samples_v2` · `samples_v3`) |
|---|---|---|---|---|---|---|
| Claude Sonnet 5.5 | F1 0.952 · FA 10% | F1 0.841 · FA 25% | F1 0.876 · FA 27% | 4 right · FA 0% | 5 right · FA 2% | $0.0072 · $0.0109 (list-price equivalent; subscription) |
| Gemini 3.8 Flash | F1 0.939 · FA 13% | F1 0.840 · FA 30% | F1 0.812 · FA 45% | 3 (+1) · FA 4% | 3 · FA 2% | $0.0019 · $0.0022 |
| Gemini 4 Argon | F1 0.952 · FA 10% | F1 0.887 · FA 18% | F1 0.911 · FA 19% | 4 · FA 0% | 3 (+1) · FA 2% | $0.0013 (intro price, half of today's) · $0.0055 |
| Gemini 3.5 Flash-Lite | F1 0.857 · FA 28% | F1 0.764 · FA 45% | F1 0.776 · FA 55% | 1 (+1) · FA 15% | 1 (+1) · FA 7% | $0.0003 · $0.0005 |
| Qwen 3.5 9B (local) | F1 0.816 · FA 35% | F1 0.744 · FA 61% | F1 0.700 · FA 79% | 2 · FA 28% | 2 (+2) · FA 13% | $0 · $0 |

FA = false alarm (correct code flagged as buggy). Some "false alarms" are real defects in the reference
solutions (11 of the 12 most-flagged on `samples_v2`, 9 of the 15 most-flagged on `samples_v3`).

## Results in detail

All numbers come from 16,751 logged reviewer calls in 17 run directories (396 of them failed at the Gemini API
spending cap and count in no rate); every call is in
`results/<run>/calls.jsonl` and every dataset in `data/`, so the tables can be rebuilt without new API
calls (`python -m reviewbench report <run dirs...>`). Rates carry Wilson 95% intervals; differences are
tested with exact McNemar on the same samples, Holm-adjusted. The full tables, per-set findings and
manual reviews are in **[docs/results.md](docs/results.md)**:

- [Synthetic bugs, HumanEval (`samples_v1`)](docs/results.md#synthetic-bugs-samples_v1-100-buggy--100-correct)
- [Subtle synthetic bugs, MBPP+ (`samples_v2`)](docs/results.md#subtle-synthetic-bugs-samples_v2-67-buggy--67-correct-mbpp)
- [Harder tasks, BigCodeBench (`samples_v3`)](docs/results.md#harder-tasks-samples_v3-150-buggy--150-correct-bigcodebench)
- [Natural bugs in Claude's code (HumanEval+, MBPP+)](docs/results.md#natural-bugs-natural_plus_v1-claude-written-solutions-humaneval-tests)
- [Writer × reviewer: Gemini-written code](docs/results.md#writer--reviewer-gemini-written-code-natural_mbpp_gemini_v1-mbpp-tests)
- [Prompt variants, repeatability, right reasons, ensembles](docs/results.md#a-third-prompt-list-edge-cases-first-edgecases_v1-claude-and-qwen-samples_v2)
- [Persona results](docs/results.md#persona-results-role-prompts-from-popular-claude-code-agents)

**Harder code raises false alarms, not misses** (`samples_v3`, BigCodeBench):

![catch and false-alarm rates, samples_v3](docs/img/samples_v3_rates.png)

**Personas** (role prompts from popular Claude Code agent collections) do not make strong reviewers better:

![persona effect](docs/img/persona_effect.png)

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
   `data/natural_mbpp_gemini_v1.jsonl`). Claude (and, for MBPP+, Gemini Flash) writes solutions to
   HumanEval and MBPP+ tasks; solutions that fail the stricter HumanEval+ / MBPP+ tests become
   buggy samples, passing ones correct samples (for MBPP+, as many as there are bugs). This is the
   realistic "review the model's code" setting. Failing solutions are reviewed by hand, because a failing
   test is not always a bug in the solution.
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

## Usage

```powershell
python -m pytest -q
python -m reviewbench build-dataset                      # -> data/samples_v1.jsonl (refuses to overwrite without --force)
python -m reviewbench build-dataset --version v2         # -> data/samples_v2.jsonl (subtle MBPP+ mutants)
python -m reviewbench build-dataset --version v3         # -> data/samples_v3.jsonl (BigCodeBench, needs faker + pyfakefs)
python -m reviewbench build-natural                      # -> data/natural_plus_v1.jsonl (Claude as writer, HumanEval+ tests)
python -m reviewbench build-natural --source mbpp        # -> data/natural_mbpp_v1.jsonl (MBPP+ tasks and tests, balanced)
python -m reviewbench build-natural --source mbpp-gemini # -> data/natural_mbpp_gemini_v1.jsonl (Gemini Flash as writer)
python -m reviewbench run --reviewers ollama --limit 5   # smoke run
python -m reviewbench run --reviewers ollama,gemini,claude --run-id my-run
python -m reviewbench run --reviewers claude --dataset data/natural_plus_v1.jsonl --run-id natural
python -m reviewbench report results/my-run              # terminal table + report.md + plots
python -m reviewbench report results/natural-mbpp-v1 --adjudication docs/natural_mbpp_v1_adjudication.json
python -m reviewbench figures                            # README figures: writer x reviewer, persona effect, samples_v3
python -m reviewbench compare-runs results/samples-v2 results/samples-v2-repeat   # repeatability
```

Re-running `run` with the same `--run-id` continues where it stopped.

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

## Graph layer (Relate)

Every benchmark result is also a graph: which writer wrote which code, which bug was injected where, and
what every reviewer said about it. The graph answers questions that are awkward in flat JSONL ("which
reviewer misses off-by-one bugs in Gemini's code?") and powers two features: `route`, which recommends a
reviewer and prompt for new code from similar past cases, and a graph-context prompt that tells a reviewer
what went wrong in similar code before.

### How it uses Relate

- **Mode: single file** (`reviewbench.rl` in the repository root, about 20 MB).
- **Why this mode:** the graph is a derived, read-mostly artifact. One file can be committed, so you can
  inspect it without building anything, and copied or deleted as a unit. In-memory mode would vanish when
  the process ends; a directory store adds nothing for one writer that rebuilds the whole graph at once.
  `graph build` recreates the file from the published `data/`, `results/` and `docs/` in about 2 seconds.
- **Used from Python, embedded** (`relate-db` on PyPI, `import relate`); no server, no API key.

What the graph models:

```
(:Writer {name})-[:WROTE]->(:Sample {key, sample_id, dataset, is_buggy, bug_line, mutation, adjudication, code, embedding})
(:Sample)-[:SOLVES]->(:Task {task_id, benchmark, prompt})
(:Sample)-[:HAS_BUG]->(:BugType {name})
(:Reviewer {name, model})-[:REVIEWED {run_id, prompt, verdict, reported_line, line_hit, explanation,
                                      cost_usd, latency_s, right_reason}]->(:Sample)
(:Sample)-[:SIMILAR_TO {score}]->(:Sample)     the 5 most similar Samples of other tasks
```

| node / relationship | count |
|---|---|
| Writer / Task / Sample / BugType / Reviewer | 3 / 493 / 1,009 / 7 / 5 |
| WROTE / SOLVES / HAS_BUG / REVIEWED / SIMILAR_TO | 1,009 / 1,009 / 430 / 15,283 / 5,045 |

- `sample_id` is unique only inside one dataset (Claude and Gemini both wrote `Mbpp/6`), so a Sample is
  keyed by `dataset:sample_id`.
- `right_reason` comes from the manual grading in `docs/right_reason_review.md` (right / partial / wrong),
  parsed from its tables; a grade that does not land on a `BUG` call stops the build.
- `embedding` is a structural code vector with no model and no key: AST node types, identifiers and
  parent>child node pairs, feature-hashed into 256 dimensions (vector index `sample_embedding`).
- `SIMILAR_TO` stores that vector neighbourhood as edges (one query: `queryNodes` per Sample, its own task
  excluded), so similarity can be walked in Cypher paths; feedback samples get outgoing edges when they are
  written, benchmark samples keep theirs (they are not relinked to later feedback); `explanation` has the fulltext index
  `review_explanation`.
- 15,283 of the 16,751 logged calls are in the graph: the repeatability run (536), the two graph-context runs (536)
  and calls that ended in an error (396) are left out.

### Setup and run

```powershell
pip install -r requirements.txt                          # includes relate-db
python -m reviewbench graph build                        # rebuilds reviewbench.rl (optional: it is committed)
python -m reviewbench graph query                        # list the saved Cypher queries; then: graph query schema
python -m reviewbench route path\to\file.py              # recommend reviewer + prompt, no API key
python -m reviewbench route path\to\file.py --json       # the same, machine-readable
python -m reviewbench route path\to\file.py --review     # then review the file with the pick (needs its key/CLI)
python -m reviewbench route path\to\file.py --review --context   # ...with the graph note in the prompt
python -m reviewbench route-backtest --min-calls 10 --prior-weights 0,50
python -m reviewbench graph context data/samples_v2.jsonl   # per-sample notes for prompt graphctx_v1
```

Or build it with Relate's own extension mount (Relate CLI below; run from the repository root, after the
`.venv` setup above):

```powershell
cd C:\path\to\review-bench          # run both from this folder: the launcher starts .venv from the current folder
relate extension install reviewbench --from relate-extension
relate run reviewbench -d my-reviews.rl
```

`relate run` starts [relate-extension/reviewbench.cmd](relate-extension/reviewbench.cmd), which runs
[reviewbench/relate_ext.py](reviewbench/relate_ext.py) in the `.venv`. The extension never opens the store:
the host owns it and serves MCP tools over stdin/stdout, and the extension sends the same statements as
`graph build` through them (index DDL to `update_schema`, `$rows` writes split under the host's 1,000-row and
8 MiB-per-line caps, reads to `read_cypher`). It prints the counts above (about 6 s here) and three starter
queries; the manifest sets `requires-fresh-store`, so it refuses a store that already holds data. The mount
spawns one executable, and Windows cannot spawn a `.py` file, so the Windows launcher is a `.cmd` file with
Python after its first line. On macOS/Linux install from `relate-extension/unix` instead (a `sh` line that starts
`.venv/bin/python` on the same file): its start-up is tested here under Git Bash with a stand-in venv, but
`relate run` itself was run on Windows only.

**Saved queries, no Relate CLI needed.** `python -m reviewbench graph query` lists the Cypher files in
[queries/](queries) (adding a `.cypher` file adds a query; its first `//` line is the description);
`graph query <name>` runs one on the embedded store, opened read-only (Relate refuses any write), and prints a
table; `graph query "MATCH ..."` runs raw Cypher the same way.

| query | what it answers |
|---|---|
| `schema` | node and relationship counts |
| `false_alarms` | false-alarm rate per reviewer, neutral prompt (the table below) |
| `shared_false_alarms` | correct samples that 3+ reviewers call buggy: suspect references, not just noise |
| `cost_per_catch` | USD per caught injected bug on the paired sets |
| `similar_but_missed` | a reviewer caught an injected bug, then missed the same bug type in a `SIMILAR_TO` neighbour |

`cost_per_catch` (neutral prompt, `samples_v1`–`v3`, 317 injected bugs each): Qwen catches 302 for $0, Flash-Lite
303 for $0.00078 per catch, Gemini Flash 312 for $0.0037, Argon 312 for $0.0070, Claude 310 for $0.019.

Query the store directly with the Relate CLI (a separate binary, not installed by pip:
`powershell -ExecutionPolicy ByPass -c "irm https://relatedb.ai/install.ps1 | iex"`, then open a new shell):

```powershell
relate query --database reviewbench.rl --mode table "MATCH (v:Reviewer)-[r:REVIEWED {prompt: 'neutral'}]->(s:Sample {is_buggy: false}) RETURN v.name AS reviewer, count(*) AS n, round(100.0 * sum(CASE WHEN r.verdict = 'BUG' THEN 1 ELSE 0 END) / count(*), 1) AS false_alarm_pct ORDER BY false_alarm_pct DESC"
```

| reviewer (neutral prompt) | correct samples reviewed | false alarms |
|---|---|---|
| Qwen 3.5 9B (`ollama`) | 948 | 42.1% |
| Gemini 3.5 Flash-Lite | 579 | 29.7% |
| Gemini 3.8 Flash | 579 | 18.1% |
| Claude Sonnet 5.5 | 579 | 12.3% |
| Gemini 4 Argon | 579 | 8.8% |

(Qwen's neutral prompt also ran again in the persona batches, so it has more calls.) Missed real bugs in
Gemini's own code (`adjudication: 'gemini_bug'`, 10 samples, neutral prompt): Gemini Flash and Argon miss 6,
Claude 4, Flash-Lite and Qwen 3; counting only catches graded `right`, Claude leads with 5.

### `route`: which reviewer for this code?

1. Vector search (`db.index.vector.queryNodes`) ranks every task by its most similar sample.
2. Graph hops `Sample -> Task -> Sample <- REVIEWED - Reviewer` collect every past verdict on those tasks.
3. Each reviewer × prompt candidate is scored on its own nearest tasks, until it has at least 10 buggy and
   10 correct calls (adversarial and persona prompts ran on fewer datasets, so a fixed neighbourhood would
   leave them with almost no data).
4. Ranking uses F1 shrunk toward the candidate's global rates (50 pseudo calls), so a few lucky local calls
   cannot win; within 0.02 of the best F1 the cheapest candidate wins, as in `review`.

It prints the recommendation, the candidates on their nearest tasks, the most similar tasks and the bugs
injected into them.

With `--review` it then reviews the file: reviewers that cannot run here (no key, no CLI, Ollama not running)
are skipped and the pick is made among the rest by the same rule. `--context` adds the graph note of
`graphctx_v1` (below) to the chosen prompt, after the code; its effect was measured only with `neutral_v1`
and was not significant, so it is off by default.

**Does it help? Leave-one-task-out backtest** (`route-backtest`): for each of the 493 tasks, route runs on
the graph without that task and is compared with the global pick (the best neutral reviewer, replaced by
another reviewer × prompt only if that one is more than 0.02 better on the samples both reviewed). Both picks
are scored on the held-out task's samples that both reviewed.

**No: there is no measured advantage over always using one good reviewer.** Default settings (`min_calls` 10,
`prior_weight` 50):

| compared with | labels | route F1 | other F1 | route $/call | other $/call |
|---|---|---|---|---|---|
| global pick | tests | 0.838 | 0.825 | 0.0032 | 0.0064 |
| always `gemini-argon/neutral` | tests | 0.864 | 0.868 | 0.0028 | 0.0028 |
| global pick | adjudicated | 0.902 | 0.908 | 0.0029 | 0.0028 |

An earlier version of this README claimed, from the first row alone, that route gives the same quality at half the
cost. **That claim is withdrawn**, because the other two rows do not support it:

- In the first row the global pick is Claude with a persona prompt on 334 of 488 tasks, logged at API list price.
  The saving comes mostly from not using Claude, and always using Gemini Argon gives the same saving without a graph.
- The test labels are wrong for part of the model-written code. In the adjudicated row, samples whose *test* is wrong
  (`reference_bug`) count as correct code, and `arguable` and `out_of_spec` samples are left out. The global pick is
  then Argon on every task, and route is no better and no cheaper.

No F1 gap here is backed by a significant difference in catches or false alarms (exact McNemar on the same samples,
Holm-adjusted). Two limits of these checks: Argon as the fixed reviewer was chosen after seeing the results, and
part of its calls were logged at its introductory price, half of today's, which lowers the cost on both sides. The
defaults were also chosen on this backtest; without shrinkage (`prior_weight` 0) route scores 0.789 against 0.799.

```powershell
python -m reviewbench route-backtest --min-calls 10 --prior-weights 0,50
python -m reviewbench route-backtest --min-calls 10 --prior-weights 50 --baseline gemini-argon/neutral
python -m reviewbench route-backtest --min-calls 10 --prior-weights 50 --adjudicated
```

### Graph context in the prompt (`graphctx_v1`)

`graph context` writes a copy of a samples file with a short note per sample, built from the graph: the bug
types and injected changes of the 3 most similar mutants of other tasks, and 2 explanations that caught a
real bug in similar code for the right reason (`line_hit` or `right_reason = 'right'`). The sample's own
task is always excluded. Prompt `graphctx_v1` is `neutral_v1` plus this note, so the note is the only
difference.

Result on `samples_v2` (67 buggy + 67 correct; both prompts in the same batch; runs `graphctx-v2` and
`graphctx-lite-v2`):

| reviewer / prompt | catch | localization | false alarm | F1 | $/call |
|---|---|---|---|---|---|
| Claude Sonnet 5.5 / `graphctx_v1` | 91.0% (61/67) | 96.7% (59/61) | 17.9% (12/67) | 0.871 | 0.0073 |
| Claude Sonnet 5.5 / `neutral_v1` | 89.6% (60/67) | 88.3% (53/60) | 22.4% (15/67) | 0.845 | 0.0062 |
| Gemini 3.5 Flash-Lite / `graphctx_v1` | 85.1% (57/67) | 89.5% (51/57) | 31.3% (21/67) | 0.786 | 0.0003 |
| Gemini 3.5 Flash-Lite / `neutral_v1` | 92.5% (62/67) | 87.1% (54/62) | 43.3% (29/67) | 0.785 | 0.0003 |

Exact McNemar on the same samples (`graphctx` only / `neutral` only), Holm-adjusted over these 4 tests:

| reviewer | catch | p (Holm) | false alarm | p (Holm) |
|---|---|---|---|---|
| Claude Sonnet 5.5 | 3 / 2 | 1.0 | 2 / 5 | 0.91 |
| Gemini 3.5 Flash-Lite | 1 / 6 | 0.38 | 1 / 9 | 0.086 |

No difference is significant. Both reviewers raise fewer false alarms with the graph note; Flash-Lite also
misses more bugs, so its F1 does not move (the note makes it more cautious, it does not make it better).
Flash-Lite's drop in false alarms is not run-to-run noise: its earlier `neutral_v1` run on the same samples
(`samples-v2`) flagged 44.8%. Claude's localization gain (7 vs 1 samples with the line found only by one
prompt, p = 0.07 unadjusted) is within its run-to-run spread (93.4% in `samples-v2`). The note costs about
230 more input tokens per call. Gemini Flash and Argon were not run (credit).

### `route --html`: the decision as a graph

`route FILE --html graph.html` writes the evidence behind the recommendation as an interactive page
(`relate.viz` turns the Cypher result into a `neo4j-viz` graph; the picture at the top of this README):
the file, the similar tasks the recommended reviewer + prompt was scored on (edge label: cosine similarity),
their samples and injected bug types, and every call that reviewer made there, green when right (`BUG` on buggy
code, `OK` on correct code) and red when wrong. The two most similar bugs your team confirmed (feedback) are
added in teal, captioned `team: BUG`, whichever reviewer found them. No API key.

### `review-diff`: review a git change function by function

The benchmark measured reviewers on single functions, so a change is split into the functions it touches (top-level
functions and methods), and each is routed and reviewed on its own:

```powershell
python -m reviewbench review-diff                     # staged changes (as a pre-commit hook sees them)
python -m reviewbench review-diff --base HEAD~1       # working tree against a ref
python -m reviewbench review-diff --no-review         # only the routed reviewer per function: free, no API call
```

It reviews the repository of the current folder, so run it in this checkout (the package is not pip-installed);
for another repository use `install-hook` below. It prints one row per function (reviewer / prompt, verdict, line in the file, explanation) and exits 1 if any
function got `BUG` or could not be reviewed (no reviewer available, an error, an unreadable answer), so it can block
a commit and never passes silently. `--max-functions` (default 20) refuses larger changes, since each
function is one paid call; `--context` adds the graph note to each prompt.

To run it on every commit of any repository on this machine:

```powershell
python -m reviewbench install-hook C:\path\to\your\repo               # reviews staged functions, blocks on BUG or a failed review
python -m reviewbench install-hook C:\path\to\your\repo --no-review   # free: only the routed reviewer per function
```

It writes `.git/hooks/pre-commit` (found with `git rev-parse --git-path hooks`), which calls this checkout's
Python and store by absolute path (`python -P`, so files in the other repository cannot shadow this project's
modules), so the other repository needs no install. The hook passes `--no-record`: the other repository's code is
not written into this checkout's store. It never overwrites an existing hook: it prints the line to add
instead. A staged `.py` file that does not parse blocks the commit even with `--no-review`; `git commit
--no-verify` skips the hook once.

### Feedback: the graph grows with use

Every review made by `route --review` or `review-diff` is written into the store as graph data, with an id:

```
(:Writer {name: 'local'})-[:WROTE]->(:Sample {dataset: 'feedback', is_buggy: null, code, embedding})
    -[:SOLVES]->(:Task {task_id: 'local/<id>', benchmark: 'local'})
(:Reviewer)-[:REVIEWED {run_id: 'feedback', prompt, context, verdict, reported_line, explanation, cost_usd}]->(that Sample)
```

`python -m reviewbench feedback <id> --bug` (or `--ok`) records the team's verdict, prints whether the
reviewer was right, raised a false alarm or missed the bug, and lists the most similar code in the graph
(`SIMILAR_TO`) with its bug type and how many reviewers flagged it. From then on:

- the call counts in `route` like a benchmark call (catch, false alarm, cost), for code similar to it;
- a confirmed bug appears in the graph note (`--context`, MCP `similar_bugs`) under
  "Bugs your team confirmed in similar code", so the next review of similar code is told about it.

Until it is labeled, a review is in the graph but counts nowhere: with `is_buggy` null every count in the route
query is 0, and it is not shown as a similar task. Feedback never changes the published results: `route-backtest`
and `graph context` (the measured prompt inputs) leave feedback out. One labeled call moves a candidate's F1 only
slightly (route needs at least 10 buggy and 10 correct calls per candidate and shrinks toward global rates), so the
graph learns slowly by design. Rows are kept in `data/feedback.jsonl` (gitignored: it holds your code) and
re-imported by `graph build`.

### `search`: what did reviewers say before, and were they right?

```powershell
python -m reviewbench search "off by one"
python -m reviewbench search "empty list" --reviewer claude --limit 5
python -m reviewbench search "mutable OR default" --json
```

A fulltext index on the explanations of the 15,283 reviewer calls, joined in the same Cypher query to who said
it, about which code, which injected bug, and whether the verdict was right. Right means: by the manual
adjudication where there is one (on the natural-bug sets a failing test is often a wrong reference, so `OK` is
right; arguable samples are counted as unjudged), else by whether the sample is buggy. The first table answers
"when a reviewer says this, how often is it right?": for "off by one", Claude was right on all 13 matches, Gemini
Flash on all 6, Argon on all 5 judged, Qwen on 18 of 23 and Flash-Lite on 3 of 5.

Plain words must all match, `and`/`or`/`not` in lower case included (`off by one` finds the 56 explanations
that say it; the index default, any word, found 3,869); `AND`, `OR`, `NOT` in capitals work as operators.
A quoted phrase (`'"off by one"'`) matches adjacent words (Relate 1.6 fulltext phrase terms). Wildcards, fuzzy terms,
boosts and fields are refused with a message.

### `graph insights`: blind spots

`python -m reviewbench graph insights` runs multi-hop Cypher over the store and writes
[docs/graph_insights.md](docs/graph_insights.md); with `--html docs/graph_insights.html` also one self-contained
page (no script, light and dark mode; download and open it, GitHub shows HTML as source):

![Graph insights page: real bugs x reviewers](docs/img/graph_insights.jpg)


- **Real bugs no reviewer names.** Of the 22 real writer bugs (manual adjudication), 8 were named for the right
  reason by none of the 5 reviewers, and 5 by exactly one; the local Qwen is the only one for 3 of those 5,
  although it raises the most false alarms of all five.
- **Writer × reviewer** on the same MBPP+ tasks, reproducing the same-model counts above from the graph.
- **Catch per injected bug type** and reviewer (`comparison_flip` and `remove_branch` have the most misses).

A path query over `SIMILAR_TO` (Relate CLI): Gemini's real bugs, the most similar injected bugs, and who
pinpointed those:

```powershell
relate query --database reviewbench.rl --mode markdown "MATCH (s:Sample {adjudication: 'gemini_bug'})-[sim:SIMILAR_TO]->(n:Sample)-[:HAS_BUG]->(b:BugType) WHERE b.name <> 'natural' MATCH (v:Reviewer)-[r:REVIEWED {prompt: 'neutral', line_hit: true}]->(n) RETURN s.sample_id AS gemini_bug, n.sample_id AS similar_mutant, b.name AS bug_type, round(sim.score, 3) AS similarity, collect(DISTINCT v.name) AS pinpointed_by ORDER BY similarity DESC LIMIT 5"
```

### MCP server for coding agents

```powershell
claude mcp add review-bench -- C:\path\to\review-bench\.venv\Scripts\python.exe -m reviewbench mcp
```

Four tools over the same graph: `recommend_reviewer(code)` (no API call), `similar_bugs(code)` (the graph
note), `search_reviews(query, limit)` (the `search` command) and `review_code(code, task, with_graph_note)` (one paid call by the recommended reviewer that can run on
this machine). Graph reads are read-only; `review_code` does not record feedback (an agent labeling its own
reviews would bias the data). Relate's own MCP surface gives raw read-only Cypher on the same store and works
side by side:

```powershell
claude mcp add relate-reviewbench -- relate serve --database C:\path\to\review-bench\reviewbench.rl --mcp stdio --read-only
```

### Bolt: query the store with the official Neo4j driver

```powershell
relate serve --database reviewbench.rl --bolt 7687 --read-only --auth none
```

```python
from neo4j import GraphDatabase  # pip install neo4j

with GraphDatabase.driver("bolt://127.0.0.1:7687") as driver:
    records, _, _ = driver.execute_query(
        "MATCH (v:Reviewer)-[r:REVIEWED]->() RETURN v.name AS reviewer, count(r) AS reviews ORDER BY reviews DESC")
    for r in records:
        print(r["reviewer"], r["reviews"])   # ollama 5368, claude 3379, gemini-lite 3125, gemini 2000, gemini-argon 1411
```

### Paid LLMs and keys

Without any key or CLI: `graph build`, `route` (also `--json`, `--html`, `--context` without `--review`),
`route-backtest`, `review-diff --no-review`, `feedback`, `search`, `graph insights`, `graph query`, the MCP tools
`recommend_reviewer`, `similar_bugs` and `search_reviews`, and all Cypher/Bolt queries.

A review (`route --review`, `review-diff`, `review`, MCP `review_code`) calls one reviewer; reviewers whose key
or CLI is missing are skipped and the pick is made among the rest:

| reviewer | provider, model (`config.yaml`) | what it needs |
|---|---|---|
| `gemini`, `gemini-lite`, `gemini-argon` | Google Gemini API: `gemini-3.8-flash`, `gemini-3.5-flash-lite`, `gemini-4-argon` | `GEMINI_API_KEY=...` in `.env` in the repository root (gitignored) |
| `claude` | Anthropic, `claude-sonnet-5-5` via the Claude Code CLI | `claude` CLI installed and signed in |
| `ollama` | local, `qwen3.5:9b` | Ollama running, `ollama pull qwen3.5:9b` (free) |

A review costs well under one cent (logged list-price equivalent: Flash-Lite $0.0003, Gemini Flash $0.0014–0.0022,
Claude $0.007–0.011 per call on the benchmark). No key is committed.

## Known limitations

- Injected bugs are small and synthetic; HumanEval functions are short.
- HumanEval may be in the models' training data.
- Few prompt variants: neutral and adversarial for every reviewer, an edge-case prompt and 7 personas
  for some. Results can depend on prompt wording; the personas are other people's texts, used as written.
- Persona stage 2 does not cover every reviewer and set: Argon ran two personas on `samples_v2`,
  the natural-bug sets were reviewed with personas by Claude, Qwen and Flash-Lite only
  (API credit; see [Persona results](docs/results.md#persona-results-role-prompts-from-popular-claude-code-agents)).
- Small samples (92–300 per set); see the confidence intervals next to every rate.
- "Correct" means "passes the dataset's tests" (HumanEval, MBPP+, BigCodeBench). Some reference solutions
  disagree with their task text, so some false alarms are real findings (see the manual reviews).
- Reviewers do not run under identical settings: thinking cannot be fully turned off for Gemini or
  Claude (each uses its lowest level, logged per call), and `claude -p` has no temperature control.
- Natural bugs have no known bug line, so localization is not scored for them.
- Test labels for natural bugs are noisy: of 53 failing Claude solutions (7 HumanEval+, 46 MBPP+), only
  12 are clear Claude bugs on manual review; of 60 failing Gemini solutions, 10. MBPP tasks are one
  sentence plus one example, so many expected behaviours are never stated. The manual classes and the
  right-reason grades are one person's judgement.
- Real natural bugs are few (10 per writer on MBPP+, 2 on HumanEval+), so the writer × reviewer and
  right-reason findings are counts, not rates with tight intervals.
- `samples_v3` (BigCodeBench) uses only tasks that need the standard library, numpy and pandas, and its
  canonical solutions were verified on Windows only (48 of 515 excluded here; another OS would exclude a
  different set). Its bugs are injected mutations, not model-written; only the 15 false alarms shared by
  the three strong reviewers were checked by hand.
- Only two writers (Claude Sonnet 5.5, Gemini 3.8 Flash), both strong models; the same-model question is
  not tested for weak writers.

## Project layout

```
reviewbench/
  dataset.py    HumanEval, MBPP+ and BigCodeBench loading, canonical verification, build-dataset
  mutate.py     AST mutation operators
  sandbox.py    run code + tests in a subprocess with a timeout
  writer.py     natural bugs: Claude or Gemini as writer
  reviewers/    base.py (interface, prompts, parsing), ollama.py, gemini.py, claude.py
  runner.py     resume, retries, per-reviewer concurrency, budget cap, JSONL logging
  scoring.py    metrics, Wilson CI, McNemar, Holm
  report.py     report.md + plots
  figures.py    cross-run README figures (writer x reviewer, persona effect, samples_v3)
  review.py     review command: rank reviewers by benchmark F1, pick the best available
  graph.py      graph build: data, runs and manual reviews into the Relate store, code embedding
  route.py      route command and its leave-one-task-out backtest
  graphctx.py   graph context notes for prompt graphctx_v1 (incl. team-confirmed bugs)
  viz.py        route --html: the route decision as an interactive graph
  diff.py       review-diff: the functions a git change touches
  feedback.py   reviews recorded into the graph, labeled by `feedback`
  search.py     search: fulltext over reviewer explanations, joined to the graph
  relate_ext.py `relate run reviewbench`: graph build through Relate's extension mount (MCP client)
  insights.py   graph insights: real-bug blind spots, writer x reviewer, catch per bug type
  queries.py    graph query: saved Cypher files in queries/, or raw Cypher, read-only
  mcp_server.py MCP server: recommend_reviewer, similar_bugs, search_reviews, review_code
examples/       max_gap.py: an off-by-one example for route
queries/        saved Cypher queries for `graph query` (one .cypher file each)
reviewbench.rl  the Relate store (single file, rebuilt by `graph build`)
relate-extension/  Relate extension package: extension.json + reviewbench.cmd (`relate run reviewbench`)
prompts/        neutral_v1, adversarial_v1, edgecases_v1, graphctx_v1, writer_v1, writer_mbpp_v1
  personas/     7 persona system prompts (MIT, sources in each file header) + LICENSES.md
docs/           results.md (full result tables), manual reviews (adjudication, right-reason grading), images
config.yaml     models, prices, budgets, concurrency
tests/          pytest
```

## License

MIT, see [LICENSE](LICENSE). The persona prompts in `prompts/personas/` are third-party texts under their own
MIT licenses ([LICENSES.md](prompts/personas/LICENSES.md)). HumanEval, MBPP+ and BigCodeBench samples in
`data/` come from their public datasets and keep those datasets' licenses.
