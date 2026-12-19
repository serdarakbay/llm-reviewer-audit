# Feedback graph: reviews and team verdicts grow the graph

## Intent
Today the graph is read-only benchmark history. The graph should grow with use: every review run through the tool is written into the store, the user
confirms or rejects it with one command, and the next `route` / `similar_bugs` sees that evidence.

## Goals
- `route --review` and `review-diff` (not `--no-review`) record each review: a new `Sample` (the reviewed code,
  embedded like the benchmark samples), its own `Task`, writer `local`, and a `REVIEWED` edge with verdict,
  line, explanation, cost. Each record gets a short id, printed after the review.
- `python -m reviewbench feedback <id> --bug | --ok` sets `is_buggy` on that Sample. From then on its call counts
  in `route` (tp/fn/fp/tn follow from is_buggy + verdict, as for benchmark samples).
- Unlabeled reviews count nowhere in the F1 math (`is_buggy` null, so every CASE branch gives 0) but are still
  in the graph.
- Confirmed bugs from feedback show up in the graph note (`similar_bugs` MCP tool, `--context`) as
  "your team confirmed a bug in similar code: <explanation>".
- `graph build` keeps them: the source of truth is `data/feedback.jsonl` (one row per review, label updated in
  place), re-imported on rebuild; the live store is written at the same time so no rebuild is needed.

## Non-goals
- No change to the routing math, defaults or backtest. One feedback call barely moves F1 with min_calls=10;
  the README says so honestly (the graph learns slowly, by design shrinkage keeps it stable).
- No MCP write tool (agents labeling their own reviews would bias the data). Possible later.
- No multi-user locking.

## Anti-goals
- Feedback must never change published benchmark numbers (README/report come from `results/`, untouched).
- An unlabeled review must never count as a correct or buggy sample.

## Constraints
- Relate store opened read-write only for the write; all reads stay read-only.
- Need to verify Relate updates the vector index on `CREATE` after the index exists (check before building).

## Approaches
1. **Store + JSONL, label by id (picked).** Simple, survives rebuild, one new command.
2. Store only: lost on `graph build` (which deletes the file). Rejected.
3. Ask the label interactively right after the review: breaks pre-commit hook and scripted use. Rejected.

## Left to the builder
- Id format (e.g. 8 hex chars of a hash of code + timestamp), table output wording, test layout.
