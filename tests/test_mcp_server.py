import pytest
from mcp.server.mcpserver.exceptions import ToolError

from reviewbench.mcp_server import recommend_reviewer, similar_bugs

CODE = "def max_gap(xs):\n    ys = sorted(xs)\n    best = 0\n    for i in range(len(ys) - 2):\n" \
       "        best = max(best, ys[i + 1] - ys[i])\n    return best\n"


def test_recommend_reviewer_reads_the_committed_store_and_stays_short():
    out = recommend_reviewer(CODE)
    assert out["recommendation"]["reviewer"] and "tasks" not in out["recommendation"]
    assert 0 < len(out["candidates"]) <= 5 and all("tasks" not in c for c in out["candidates"])
    assert out["similar_tasks"] and out["bug_types_in_similar_tasks"]


def test_similar_bugs_and_invalid_code():
    assert "Bugs injected into similar functions:" in similar_bugs(CODE)
    with pytest.raises(ToolError, match="not valid Python"):
        recommend_reviewer("def f(:")


def test_search_reviews_returns_top_hits_and_reviewer_stats_from_the_committed_store():
    from reviewbench.mcp_server import search_reviews

    out = search_reviews("off by one", limit=3)
    assert len(out["hits"]) == 3 and {"reviewer", "verdict", "explanation", "right"} <= out["hits"][0].keys()
    assert sum(r["hits"] for r in out["by_reviewer"]) == out["total_hits"] > 3
    assert search_reviews("off by one", limit=-1)["hits"] == []
    assert search_reviews('"off by one"')["total_hits"] == out["total_hits"]
    with pytest.raises(ToolError, match="wildcards"):
        search_reviews("off*")


def test_only_the_paid_tool_is_not_marked_read_only():
    import asyncio

    from reviewbench.mcp_server import server

    hints = {t.name: t.annotations.read_only_hint for t in asyncio.run(server.list_tools())}
    assert hints == {"recommend_reviewer": True, "similar_bugs": True, "search_reviews": True, "review_code": False}
