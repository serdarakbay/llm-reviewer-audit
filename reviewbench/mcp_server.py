"""MCP server (stdio): the review-bench graph as tools for coding agents. Run: python -m reviewbench mcp

A coding agent that just wrote a function can ask which reviewer to trust for this kind of code, what went wrong in
similar code before, and, if it wants, get a second-opinion review from that reviewer. All graph reads open
reviewbench.rl read-only. For raw Cypher on the same store, Relate's own MCP surface works side by side:
relate serve --database reviewbench.rl --mcp stdio --read-only

Nothing here may print to stdout: in stdio mode stdout is the protocol channel.
"""

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from reviewbench.config import ROOT, load_config

STORE = ROOT / "reviewbench.rl"
TOP = 5  # candidates returned: enough to compare, short enough for an agent's context

server = MCPServer(
    "review-bench",
    instructions="Benchmark-backed code review routing. Before trusting a review of Python code, call "
                 "recommend_reviewer: it finds similar code in a graph of 15,000 graded reviewer calls and says "
                 "which reviewer + prompt caught bugs there with the fewest false alarms, and why. similar_bugs "
                 "lists bugs found in similar code. search_reviews finds past reviews by what they said (fulltext). "
                 "review_code runs that reviewer (paid API call).",
)


def _route(code: str, available: list[str] | None = None, note: bool = False) -> tuple[dict, str]:
    import relate

    from reviewbench.graphctx import graph_context
    from reviewbench.route import route

    cfg = load_config()
    db = relate.connect(str(STORE), read_only=True)
    try:
        result = route(db, code, min_calls=cfg["route"]["min_calls"], prior_weight=cfg["route"]["prior_weight"],
                       f1_tolerance=cfg["review"].get("f1_tolerance", 0.0), available=available)
        return result, graph_context(db, code, exclude_task="") if note else ""
    except SyntaxError as e:  # the graph is built from Python ASTs: say so instead of a bare tool failure
        raise ToolError(f"code is not valid Python: {e}") from e
    finally:
        db.close()


def _brief(result: dict) -> dict:
    """The route result without per-task evidence lists, top candidates only."""
    rec = result["recommendation"]
    return {
        "recommendation": rec and {k: v for k, v in rec.items() if k != "tasks"},
        "candidates": [{k: v for k, v in c.items() if k != "tasks"} for c in result["candidates"][:TOP]],
        "similar_tasks": result["neighbours"],
        "bug_types_in_similar_tasks": result["bug_types"],
    }


@server.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
def recommend_reviewer(code: str) -> dict:
    """Which LLM reviewer + prompt to trust for this Python code, from similar benchmark tasks (no API call).

    Vector search over the graph finds the most similar tasks; each candidate is scored on its own nearest tasks
    (F1 shrunk toward its global rates; within 0.02 F1 the cheapest wins). Returns the recommendation with its
    reason, the top candidates (F1, catch rate, false-alarm rate, $/call), the similar tasks and their bug types.
    """
    return _brief(_route(code)[0])


@server.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
def similar_bugs(code: str) -> str:
    """Bugs injected into the most similar functions in the graph, and explanations reviewers gave when they
    caught a real bug in similar code for the right reason. Patterns to check; they may not apply."""
    return _route(code, note=True)[1] or "Nothing similar in the graph."


# Not read-only: it changes no data but spends money, and clients may run read-only tools without asking.
@server.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=True))
def review_code(code: str, task: str = "", with_graph_note: bool = False) -> dict:
    """Second-opinion review of Python code by the reviewer recommend_reviewer picks among those that can run on
    this machine (API key, CLI or local server present). Makes one paid LLM call (usually under $0.01).

    task: what the code should do (optional; inferred from the code if empty). with_graph_note: add the
    similar_bugs note to the prompt (measured effect: fewer false alarms, not significant). Returns verdict
    (BUG/OK/PARSE_ERROR), reported line, explanation, reviewer, prompt and cost."""
    from reviewbench.review import NO_TASK, picked_reviewer
    from reviewbench.reviewers import available_reviewers

    cfg = load_config()
    available, skipped = available_reviewers(cfg)
    result, note = _route(code, available, with_graph_note)
    rec = result["recommendation"]
    if not rec:
        return {"error": "no reviewer can run here", "skipped": skipped}
    reviewer, prompt = picked_reviewer(cfg, rec, note)
    r = reviewer.review(task or NO_TASK, code, note)
    return {"verdict": r.verdict, "line": r.line, "explanation": r.explanation,
            "reviewer": f"{reviewer.name}/{reviewer.model}", "prompt": f"{prompt.name}_{prompt.version}",
            "why_this_reviewer": rec["reason"], "skipped_reviewers": skipped,
            "cost_usd": r.cost_usd, "latency_s": r.latency_s}


@server.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
def search_reviews(query: str, limit: int = 10) -> dict:
    """Fulltext search over the explanations of 15,283 reviewer calls (e.g. "off by one", "empty list"; plain words
    must all match, AND/OR/NOT in capitals allowed, a "quoted phrase" matches adjacent words, no wildcards). Returns the top `limit` matching reviews (reviewer, verdict, code sample, injected bug type,
    whether the verdict was right) and, over all matches, how often each reviewer was right when it said this."""
    import relate

    from reviewbench.search import search

    db = relate.connect(str(STORE), read_only=True)
    try:
        res = search(db, query)
    except ValueError as e:
        raise ToolError(f"bad search query: {e}") from e
    finally:
        db.close()
    return {"hits": res["hits"][:max(limit, 0)], "total_hits": len(res["hits"]), "by_reviewer": res["by_reviewer"]}


def main() -> None:
    server.run("stdio")
