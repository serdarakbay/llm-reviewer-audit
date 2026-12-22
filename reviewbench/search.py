"""`search`: fulltext search over every reviewer explanation, joined to the graph in the same Cypher query.

The fulltext index `review_explanation` (graph build) finds REVIEWED edges by their explanation text; graph hops then
add who said it, about which code, which injected bug type, and whether the verdict was right. So a phrase becomes
evidence: "when a reviewer says *off by one*, how often is it right, and on which bugs?"
"""

import re

# Whether BUG was the right verdict on an adjudicated sample (report.py ADJUDICATION): a failing test is not a bug
# when the reference is wrong, and arguable / out-of-spec samples have no right verdict. Otherwise: is_buggy.
SHOULD_FLAG = {"claude_bug": True, "gemini_bug": True, "visible_bug": True, "reference_bug": False,
               "arguable": None, "out_of_spec": None}


def should_flag(is_buggy: bool | None, adjudication: str | None) -> bool | None:
    """True if BUG is the right verdict, False if OK is, None if unjudged (arguable, or unlabeled feedback)."""
    return SHOULD_FLAG[adjudication] if adjudication else is_buggy

SEARCH = """
CALL db.index.fulltext.queryRelationships('review_explanation', $query) YIELD relationship AS r, score
MATCH (v:Reviewer)-[r]->(s:Sample)-[:SOLVES]->(t:Task)
WHERE $reviewer IS NULL OR v.name = $reviewer
OPTIONAL MATCH (s)-[:HAS_BUG]->(b:BugType)
RETURN v.name AS reviewer, r.prompt AS prompt, r.verdict AS verdict, r.explanation AS explanation,
       r.line_hit AS line_hit, s.is_buggy AS is_buggy, s.adjudication AS adjudication, s.dataset AS dataset,
       s.sample_id AS sample,
       t.task_id AS task, b.name AS bug_type, score
ORDER BY score DESC, dataset, sample, reviewer, prompt
"""


def all_words(query: str) -> str:
    """Plain words must all match ("off by one" -> off AND by AND one; hyphens split): the index default is OR, and
    "one" alone matches thousands of unrelated explanations. A query with AND/OR/NOT, quotes or parentheses is
    passed through as written."""
    if re.search(r"[*?~^:+\[\]{}\\/]", query):
        raise ValueError(f"{query!r}: wildcards, fuzzy, boosts and fields are not supported; use plain words")
    if re.search(r"\b(AND|OR|NOT)\b|[()\"]", query):
        return query
    words = re.findall(r"\w+", query)
    if not words:
        raise ValueError(f"{query!r}: no words to search for")
    return " AND ".join(words)


def search(db, query: str, reviewer: str | None = None) -> dict:
    """Every review whose explanation matches `query` (all plain words, or AND/OR/NOT in capitals as written; a
    "quoted phrase" matches adjacent words), best first, and per reviewer how many of those verdicts were right: by the adjudication
    where there is one (natural bugs, samples_v2), else by whether the sample is buggy. Raises ValueError on query syntax Relate
    rejects."""
    terms = all_words(query)
    if reviewer and not db.execute("MATCH (v:Reviewer {name: $r}) RETURN count(v) AS n", {"r": reviewer}).single()["n"]:
        raise ValueError(f"unknown reviewer {reviewer!r}")
    try:
        hits = [dict(h) for h in db.execute(SEARCH, {"query": terms, "reviewer": reviewer})]
    except Exception as e:  # relate reports bad fulltext syntax as a generic error: give the user its message
        if "fulltext" in str(e).lower():
            raise ValueError(str(e)) from e
        raise
    stats: dict[str, dict] = {}
    for h in hits:
        flag = should_flag(h["is_buggy"], h["adjudication"])
        h["right"] = None if flag is None else (h["verdict"] == "BUG") == flag
        s = stats.setdefault(h["reviewer"], {"reviewer": h["reviewer"], "hits": 0, "right": 0, "wrong": 0,
                                             "unjudged": 0})
        s["hits"] += 1
        s[{True: "right", False: "wrong", None: "unjudged"}[h["right"]]] += 1
    return {"hits": hits, "by_reviewer": sorted(stats.values(), key=lambda s: (-s["hits"], s["reviewer"]))}
