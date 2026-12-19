# Four graph features

User asked for all four, in the order I choose: 1 → 2 → 3 → 4; 4 is cut if time runs short.
Anti-goal for all: no published number changes, no paid calls.

## 1. Fulltext search over review explanations (`search`)
- `graph build` adds `CREATE FULLTEXT INDEX review_explanation FOR ()-[r:REVIEWED]-() ON EACH [r.explanation]`
  (checked: Relate indexes relationships, also ones created later; phrases in quotes are not supported).
- `search(db, query, reviewer=None) -> {"hits": [...], "by_reviewer": [...]}`: fulltext hits joined in the same
  Cypher query to Reviewer, Sample, Task, BugType. A hit is right when `(verdict == "BUG") == is_buggy`; unlabeled
  feedback is neither. `by_reviewer`: hits, right, wrong per reviewer: "when Claude says *off by one*, how often
  is it right?"
- CLI `python -m reviewbench search "off by one" [--reviewer R] [--limit 10] [--json]`; MCP tool
  `search_reviews(query, limit)`. Unsupported query syntax: clear error, exit 1.

## 2. Feedback in `route --html`
- Labeled feedback samples in the shown evidence get their own color and the caption "team: BUG/OK"; a
  team-confirmed bug similar to the file is added to the picture even if it is not in the recommended
  reviewer's evidence (top 2, as in the graph note).

## 3. `graph insights`
- Canned multi-hop Cypher queries, printed as tables and written to `docs/graph_insights.md`: miss rate per
  reviewer × bug type; bugs only one reviewer caught; writer × reviewer real-bug catches. Every number comes from
  the store (the same runs as README).

## 4. `SIMILAR_TO` edges (optional)
- `graph build` links each Sample to its 5 nearest Samples of other tasks (vector index), with the score.
  Use: a path query new code → similar sample → caught bug, shown in `route`. Decided after 1–3.
