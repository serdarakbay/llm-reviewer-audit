"""Graph context for the reviewer prompt (prompt `graphctx_v1`): what went wrong in similar code before.

For a sample, vector search finds the most similar Samples of OTHER tasks (the sample's own task is always
excluded, so no answer leaks in), then two graph reads build a short note:
  - bug patterns: (Sample)-[:HAS_BUG]->(BugType) plus the injected change (Sample.mutation) of the nearest mutants;
  - past catches: explanations on (Reviewer)-[:REVIEWED]->(buggy Sample) edges that found the bug for the right
    reason (reported line within +-1 of the injected line, or graded `right` for natural bugs);
  - team-confirmed bugs: BUG explanations on reviews recorded by the tool that the team labeled buggy (feedback.py).
"""

import json
from dataclasses import replace
from pathlib import Path

from reviewbench.graph import embed
from reviewbench.reviewers.base import Prompt

CODE_SLOT = "{code}\n\n"

PATTERNS = """
CALL db.index.vector.queryNodes('sample_embedding', $n, $vector) YIELD node, score
MATCH (node)-[:SOLVES]->(t:Task)
WHERE t.task_id <> $task AND node.mutation IS NOT NULL
MATCH (node)-[:HAS_BUG]->(b:BugType)
RETURN b.name AS bug_type, node.mutation AS mutation, score
ORDER BY score DESC, node.key LIMIT $k
"""
CATCHES = """
CALL db.index.vector.queryNodes('sample_embedding', $n, $vector) YIELD node, score
MATCH (node)-[:SOLVES]->(t:Task)
WHERE t.task_id <> $task AND node.is_buggy
MATCH (:Reviewer)-[r:REVIEWED {verdict: 'BUG'}]->(node)
WHERE r.line_hit = true OR r.right_reason = 'right'
WITH node, score, r ORDER BY size(r.explanation), r.explanation
WITH node, score, collect(r.explanation)[0] AS explanation
RETURN explanation, score ORDER BY score DESC, node.key LIMIT $k
"""
# reviews recorded by the tool (feedback.py) that the team labeled as real bugs
TEAM = """
CALL db.index.vector.queryNodes('sample_embedding', $n, $vector) YIELD node, score
MATCH (node)-[:SOLVES]->(t:Task)
WHERE t.task_id <> $task AND node.dataset = 'feedback' AND node.is_buggy = true
MATCH (:Reviewer)-[r:REVIEWED {verdict: 'BUG'}]->(node)
RETURN r.explanation AS explanation, score ORDER BY score DESC, node.key LIMIT $k
"""


def graph_context(db, code: str, exclude_task: str, n_patterns: int = 3, n_catches: int = 2, n_team: int = 2) -> str:
    """Short note for the {context} slot of graphctx_v1; empty if the graph has nothing similar."""
    params = {"n": db.execute("MATCH (s:Sample) RETURN count(s) AS n").single()["n"], "vector": embed(code),
              "task": exclude_task}
    lines = []
    patterns = list(db.execute(PATTERNS, {**params, "k": n_patterns}))
    if patterns:
        lines.append("Bugs injected into similar functions:")
        lines += [f"- {p['bug_type']}: {p['mutation']}" for p in patterns]
    catches = list(db.execute(CATCHES, {**params, "k": n_catches}))
    if catches:
        lines.append("How reviewers found real bugs in similar functions:")
        lines += [f"- {c['explanation'].strip()}" for c in catches]
    team = list(db.execute(TEAM, {**params, "k": n_team}))
    if team:
        lines.append("Bugs your team confirmed in similar code:")
        lines += [f"- {t['explanation'].strip()}" for t in team]
    return "\n".join(lines)


def with_context(prompt: Prompt) -> Prompt:
    """`prompt` with the graphctx_v1 note block inserted after the code, where graphctx_v1 has it.

    For neutral_v1 (and personas, whose user prompt is neutral_v1) this gives graphctx_v1 exactly; the note was
    measured only there, other prompts get the same block in the same place."""
    ctx = Prompt.load("graphctx_v1").template
    note = ctx[ctx.index(CODE_SLOT) + len(CODE_SLOT):ctx.index("{context}\n\n") + len("{context}\n\n")]
    if CODE_SLOT not in prompt.template or "{context}" in prompt.template:
        raise ValueError(f"cannot add the graph note to prompt {prompt.name}_{prompt.version}")
    return replace(prompt, name=f"{prompt.name}+graphctx",
                   template=prompt.template.replace(CODE_SLOT, CODE_SLOT + note, 1))


def add_context(db, samples_path: Path, out_path: Path) -> list[dict]:
    """Copy of a samples file with a `context` field per sample (the sample's own code is the query)."""
    with samples_path.open(encoding="utf-8") as f:
        samples = [json.loads(line) for line in f if line.strip()]
    # n_team=0: benchmark prompt inputs never depend on local feedback in the store
    out = [{**s, "context": graph_context(db, s["code"], s["task_id"], n_team=0)} for s in samples]
    out_path.write_text("".join(json.dumps(s) + "\n" for s in out), encoding="utf-8", newline="\n")
    return out
