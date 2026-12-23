# Graph layer (Relate)

Back to the [README](../README.md).

**Status: kept as a record, not the recommended way to use this project.** The backtest found no advantage of `route` over always
using one good reviewer. To find that reviewer for your own code, use
[`try-repo`](../README.md#try-reviewers-on-your-own-project).

Every benchmark result is also a graph: which writer wrote which code, which bug was injected where, and
what every reviewer said about it. The graph answers questions that are awkward in flat JSONL ("which
reviewer misses off-by-one bugs in Gemini's code?") and powers two features: `route`, which recommends a
reviewer and prompt for new code from similar past cases, and a graph-context prompt that tells a reviewer
what went wrong in similar code before.

![route: max_gap.py (orange) linked by vector similarity to its most similar benchmark tasks (purple); the recommended reviewer's verdicts on their samples, green when right and red when wrong](img/route_graph.png)

**Use case.** Coding agents and developers ask a second LLM to review code, but it is often unclear which
reviewer to trust for which kind of code. A cheap model raises false alarms on correct code; a strong one costs more
(Gemini Flash-Lite $0.0003 per review here, Claude Sonnet $0.007–0.011). This project measured that (the
benchmark), and the graph turns those measurements into a decision for code the benchmark never saw
([no better than always using one good reviewer](#route-which-reviewer-for-this-code) in the backtest):
`route` picks a reviewer + prompt, `review-diff` reviews each function a git change touches with its own pick,
`search` finds what reviewers said before (and whether they were right), `graph insights` shows the blind spots
no reviewer covers, `graph query` runs saved Cypher questions without the Relate CLI, the MCP server gives the same to coding agents, and `feedback` lets the team confirm or
reject each review so the graph grows with use.

## Quick start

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

## How it uses Relate

- **Mode: single file** (`reviewbench.rl` in the repository root, about 20 MB).
- **Why this mode:** the graph is a derived, read-mostly artifact. One file can be committed, so you can
  inspect it without building anything, and copied or deleted as a unit. In-memory mode would vanish when
  the process ends; a directory store adds nothing for one writer that rebuilds the whole graph at once.
  `graph build` recreates the file from the published `data/`, `results/` and `docs/` in about 2 seconds.
- **Used from Python, embedded** (`relate-db` on PyPI, `import relate`); no server, no API key.
- **Relate features used:** single-file store; embedded Python API; vector index + `db.index.vector.queryNodes`
  in the same Cypher query as the graph hops (`route`), and per node inside one query to store the k-nearest
  neighbours as `SIMILAR_TO` edges; fulltext index on relationships + `db.index.fulltext.queryRelationships`
  joined to graph hops (`search`); `UNION` (`--html`); `UNWIND` batch writes (`graph build`); `MERGE` + live
  writes into the store after a review (feedback); `read_only` connections for every read; `relate.viz` +
  `neo4j-viz` for the interactive HTML graph; `relate serve` for Relate's own MCP surface and for Bolt access;
  a command-kind extension (`relate run reviewbench`) that builds the same graph through Relate's extension
  mount and its `update_schema` / `write_cypher` / `read_cypher` tools.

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
- `right_reason` comes from the grading in `docs/right_reason_review.md` (right / partial / wrong),
  parsed from its tables; a grade that does not land on a `BUG` call stops the build.
- `embedding` is a structural code vector with no model and no key: AST node types, identifiers and
  parent>child node pairs, feature-hashed into 256 dimensions (vector index `sample_embedding`).
- `SIMILAR_TO` stores that vector neighbourhood as edges (one query: `queryNodes` per Sample, its own task
  excluded), so similarity can be walked in Cypher paths; feedback samples get outgoing edges when they are
  written, benchmark samples keep theirs (they are not relinked to later feedback); `explanation` has the fulltext index
  `review_explanation`.
- 15,283 of the 16,751 logged calls are in the graph: the repeatability run (536), the two graph-context runs (536)
  and calls that ended in an error (396) are left out.

## Setup and run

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

`relate run` starts [relate-extension/reviewbench.cmd](../relate-extension/reviewbench.cmd), which runs
[reviewbench/relate_ext.py](../reviewbench/relate_ext.py) in the `.venv`. The extension never opens the store:
the host owns it and serves MCP tools over stdin/stdout, and the extension sends the same statements as
`graph build` through them (index DDL to `update_schema`, `$rows` writes split under the host's 1,000-row and
8 MiB-per-line caps, reads to `read_cypher`). It prints the counts above (about 6 s here) and three starter
queries; the manifest sets `requires-fresh-store`, so it refuses a store that already holds data. The mount
spawns one executable, and Windows cannot spawn a `.py` file, so the Windows launcher is a `.cmd` file with
Python after its first line. On macOS/Linux install from `relate-extension/unix` instead (a `sh` line that starts
`.venv/bin/python` on the same file): its start-up is tested here under Git Bash with a stand-in venv, but
`relate run` itself was run on Windows only.

**Saved queries, no Relate CLI needed.** `python -m reviewbench graph query` lists the Cypher files in
[queries/](../queries) (adding a `.cypher` file adds a query; its first `//` line is the description);
`graph query <name>` runs one on the embedded store, opened read-only (Relate refuses any write), and prints a
table; `graph query "MATCH ..."` runs raw Cypher the same way.

| query | what it answers |
|---|---|
| `schema` | node and relationship counts |
| `right_reason` | real model-written bugs: `BUG` verdicts per reviewer and how many name the actual defect (the README table) |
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

## `route`: which reviewer for this code?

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

An earlier version of the README claimed, from the first row alone, that route gives the same quality at half the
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

## Graph context in the prompt (`graphctx_v1`)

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
An earlier `neutral_v1` run of Flash-Lite on the same samples (`samples-v2`) flagged a similar 44.8%, but its drop in
false alarms is not significant. Claude's localization gain (7 vs 1 samples with the line found only by one
prompt, p = 0.07 unadjusted) is within its run-to-run spread (93.4% in `samples-v2`). The note costs about
230 more input tokens per call. Gemini Flash and Argon were not run (credit).

## `route --html`: the decision as a graph

`route FILE --html graph.html` writes the evidence behind the recommendation as an interactive page
(`relate.viz` turns the Cypher result into a `neo4j-viz` graph; the picture at the top of this page):
the file, the similar tasks the recommended reviewer + prompt was scored on (edge label: cosine similarity),
their samples and injected bug types, and every call that reviewer made there, green when right (`BUG` on buggy
code, `OK` on correct code) and red when wrong. The two most similar bugs your team confirmed (feedback) are
added in teal, captioned `team: BUG`, whichever reviewer found them. No API key.

## `review-diff`: review a git change function by function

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

## Feedback: the graph grows with use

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

## `search`: what did reviewers say before, and were they right?

```powershell
python -m reviewbench search "off by one"
python -m reviewbench search "empty list" --reviewer claude --limit 5
python -m reviewbench search "mutable OR default" --json
```

A fulltext index on the explanations of the 15,283 reviewer calls, joined in the same Cypher query to who said
it, about which code, which injected bug, and whether the verdict was right. Right means: by the
adjudication where there is one (on the natural-bug sets a failing test is often a wrong reference, so `OK` is
right; arguable samples are counted as unjudged), else by whether the sample is buggy. The first table answers
"when a reviewer says this, how often is it right?": for "off by one", Claude was right on all 13 matches, Gemini
Flash on all 6, Argon on all 5 judged, Qwen on 18 of 23 and Flash-Lite on 3 of 5.

Plain words must all match, `and`/`or`/`not` in lower case included (`off by one` finds the 56 explanations
that say it; the index default, any word, found 3,869); `AND`, `OR`, `NOT` in capitals work as operators.
A quoted phrase (`'"off by one"'`) matches adjacent words (Relate 1.6 fulltext phrase terms). Wildcards, fuzzy terms,
boosts and fields are refused with a message.

## `graph insights`: blind spots

`python -m reviewbench graph insights` runs multi-hop Cypher over the store and writes
[docs/graph_insights.md](graph_insights.md); with `--html docs/graph_insights.html` also one self-contained
page (no script, light and dark mode; download and open it, GitHub shows HTML as source):

![Graph insights page: real bugs x reviewers](img/graph_insights.jpg)


- **Real bugs no reviewer names.** Of the 22 real writer bugs (as adjudicated by an AI assistant), 8 were named for the right
  reason by none of the 5 reviewers, and 5 by exactly one; the local Qwen is the only one for 3 of those 5,
  although it raises the most false alarms of all five.
- **Writer × reviewer** on the same MBPP+ tasks, reproducing the same-model counts of the [results](results.md) from the graph.
- **Catch per injected bug type** and reviewer (`comparison_flip` and `remove_branch` have the most misses).

A path query over `SIMILAR_TO` (Relate CLI): Gemini's real bugs, the most similar injected bugs, and who
pinpointed those:

```powershell
relate query --database reviewbench.rl --mode markdown "MATCH (s:Sample {adjudication: 'gemini_bug'})-[sim:SIMILAR_TO]->(n:Sample)-[:HAS_BUG]->(b:BugType) WHERE b.name <> 'natural' MATCH (v:Reviewer)-[r:REVIEWED {prompt: 'neutral', line_hit: true}]->(n) RETURN s.sample_id AS gemini_bug, n.sample_id AS similar_mutant, b.name AS bug_type, round(sim.score, 3) AS similarity, collect(DISTINCT v.name) AS pinpointed_by ORDER BY similarity DESC LIMIT 5"
```

## MCP server for coding agents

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

## Bolt: query the store with the official Neo4j driver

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

## Paid LLMs and keys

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

