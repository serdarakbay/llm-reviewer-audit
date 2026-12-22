"""`route` command: recommend a reviewer + prompt for new code from the graph, without an API key.

1. Vector search: embed the file (graph.embed) and rank every Task by its most similar Sample.
2. Graph traversal: from those Tasks to all their Samples and the REVIEWED edges into them.
3. Per candidate (reviewer, prompt): walk the Tasks from most to least similar, keeping only Tasks where this
   candidate has calls, until it has at least `min_calls` buggy and `min_calls` correct calls. Adversarial and
   persona prompts ran on fewer datasets, so a fixed neighbourhood would leave them with almost no data.
4. Rank by F1 shrunk toward each candidate's global rates (prior_weight pseudo calls); among candidates within
   `f1_tolerance` of the best the cheapest per call wins (as `review`). Without shrinkage a few lucky local calls
   win too often. If no candidate has enough calls, fall back to the global pick (paired_pick).
   So the pick does use local evidence (step 3), but with prior_weight=50 against about 10 buggy and 10 correct
   local calls the global rates dominate it. The nearby bug types are shown as what to watch for, not used to pick.

No measured advantage: in the leave-one-task-out backtest (`route-backtest`) route is not significantly better than
the global pick on any setting, and it does not beat always using one good reviewer (`--baseline
gemini-argon/neutral`) in quality or cost. Numbers and caveats: docs/graph.md, "Does it help?".
"""

from collections import Counter

from reviewbench.graph import embed
from reviewbench.review import pick_reviewer
from reviewbench.scoring import holm, mcnemar_exact

# One hybrid query: vector search, then graph hops Sample -> Task -> Sample <- REVIEWED - Reviewer.
NEIGHBOURHOOD = """
CALL db.index.vector.queryNodes('sample_embedding', $n, $vector) YIELD node, score
MATCH (node)-[:SOLVES]->(t:Task)
WITH t, max(score) AS sim
MATCH (t)<-[:SOLVES]-(s:Sample)<-[r:REVIEWED]-(v:Reviewer)
WHERE s.is_buggy IS NOT NULL  // unlabeled feedback reviews (feedback.py) are not evidence
RETURN t.task_id AS task, sim, v.name AS reviewer, r.prompt AS prompt,
       sum(CASE WHEN s.is_buggy AND r.verdict = 'BUG' THEN 1 ELSE 0 END) AS tp,
       sum(CASE WHEN s.is_buggy AND r.verdict <> 'BUG' THEN 1 ELSE 0 END) AS fn,
       sum(CASE WHEN NOT s.is_buggy AND r.verdict = 'BUG' THEN 1 ELSE 0 END) AS fp,
       sum(CASE WHEN NOT s.is_buggy AND r.verdict <> 'BUG' THEN 1 ELSE 0 END) AS tn,
       sum(CASE WHEN s.is_buggy IS NULL THEN 0.0 ELSE coalesce(r.cost_usd, 0.0) END) AS cost
"""
BUG_TYPES = """
MATCH (t:Task)<-[:SOLVES]-(:Sample)-[:HAS_BUG]->(b:BugType) WHERE t.task_id IN $tasks
RETURN b.name AS bug_type, count(*) AS n ORDER BY n DESC, bug_type
"""


def _f1(tp: int, fn: int, fp: int) -> float | None:
    """Same as scoring.f1 on counts: PARSE_ERROR and OK both count as not flagged; None without a true positive."""
    if tp == 0:
        return None
    precision, recall = tp / (tp + fp), tp / (tp + fn)
    return 2 * precision * recall / (precision + recall)


def rank_candidates(rows: list[dict], min_calls: int, prior: dict[str, dict] | None = None,
                    prior_weight: float = 0.0) -> list[dict]:
    """Candidates ranked by F1 on their own nearest tasks. `rows`: one per (task, reviewer, prompt) with sim and
    tp/fn/fp/tn/cost, most similar task first. Candidates without `min_calls` buggy and correct calls are dropped.

    Shrinkage: with `prior` ({candidate: {"catch_rate", "false_alarm_rate"}} on all data) and `prior_weight` w, the
    ranking F1 adds w pseudo buggy and w pseudo correct calls at the candidate's global rates, so a few lucky local
    calls cannot outrank a candidate that is strong everywhere. Shown catch and false alarm stay local."""
    acc: dict[tuple[str, str], dict] = {}
    for r in rows:  # tasks in similarity order; a candidate stops growing once it has enough calls
        a = acc.setdefault((r["reviewer"], r["prompt"]),
                           {"tp": 0, "fn": 0, "fp": 0, "tn": 0, "cost": 0.0, "tasks": [], "sims": []})
        if a["tp"] + a["fn"] >= min_calls and a["fp"] + a["tn"] >= min_calls:
            continue
        for k in ("tp", "fn", "fp", "tn", "cost"):
            a[k] += r[k]
        a["tasks"].append(r["task"])
        a["sims"].append(r["sim"])

    candidates = []
    for (reviewer, prompt), a in acc.items():
        buggy, correct = a["tp"] + a["fn"], a["fp"] + a["tn"]
        if buggy < min_calls or correct < min_calls:
            continue  # not enough evidence anywhere in the graph
        name, w = f"{reviewer}/{prompt}", prior_weight if prior else 0.0
        g = prior[name] if w else {"catch_rate": 0.0, "false_alarm_rate": 0.0}
        candidates.append({
            "reviewer": name, "f1": _f1(a["tp"] + w * g["catch_rate"], a["fn"] + w * (1 - g["catch_rate"]),
                                        a["fp"] + w * g["false_alarm_rate"]),
            "catch_rate": a["tp"] / buggy, "false_alarm_rate": a["fp"] / correct,
            "n": buggy + correct, "n_buggy": buggy, "n_correct": correct, "n_tasks": len(a["tasks"]),
            "mean_similarity": sum(a["sims"]) / len(a["sims"]), "usd_per_call": a["cost"] / (buggy + correct),
            "tasks": [{"task": t, "similarity": s} for t, s in zip(a["tasks"], a["sims"])],
        })
    candidates = [c for c in candidates if c["f1"] is not None]
    return sorted(candidates, key=lambda c: (-c["f1"], c["false_alarm_rate"], c["reviewer"]))


def route(db, code: str, k_tasks: int = 10, min_calls: int = 10, prior_weight: float = 50.0,
          f1_tolerance: float = 0.02, available: list[str] | None = None) -> dict:
    """Recommendation, candidates on their nearest tasks, the k most similar tasks and their injected bug types.

    `available`: reviewer names that can run now; the recommendation is picked among them only (None = all)."""
    n_samples = db.execute("MATCH (s:Sample) RETURN count(s) AS n").single()["n"]
    rows = list(db.execute(NEIGHBOURHOOD, {"n": n_samples, "vector": embed(code)}))
    rows.sort(key=lambda r: (-r["sim"], r["task"]))
    totals = _totals(db)
    candidates = rank_candidates(rows, min_calls, {n: _rates(t) for n, t in totals.items()}, prior_weight)

    seen: dict[str, float] = {}
    for r in rows:
        seen.setdefault(r["task"], r["sim"])
    neighbours = [{"task": t, "similarity": s} for t, s in list(seen.items())[:k_tasks]]
    bug_types = Counter({r["bug_type"]: r["n"] for r in db.execute(BUG_TYPES, {"tasks": [n["task"] for n in neighbours]})})

    def can_run(candidate: str) -> bool:
        return available is None or candidate.split("/", 1)[0] in available

    picked = pick_reviewer(candidates, [c["reviewer"] for c in candidates if can_run(c["reviewer"])], [], f1_tolerance)
    if picked:
        picked = picked[0], f"on its most similar tasks: {picked[1]}"
    else:
        picked = paired_pick({n: t for n, t in totals.items() if can_run(n)}, _paired(db), f1_tolerance)
    recommendation = None
    if picked:
        name, reason = picked
        reviewer, prompt = name.split("/", 1)
        evidence = next((c["tasks"] for c in candidates if c["reviewer"] == name), [])  # [] after the fallback
        recommendation = {"reviewer": reviewer, "prompt": prompt, "reason": reason, "tasks": evidence}
    return {"recommendation": recommendation, "candidates": candidates, "neighbours": neighbours,
            "bug_types": dict(bug_types.most_common())}


# --- leave-one-task-out backtest: does routing by similar code beat one global best candidate? ---
TASK_COUNTS = """
MATCH (t:Task)<-[:SOLVES]-(s:Sample)<-[r:REVIEWED]-(v:Reviewer)
RETURN t.task_id AS task, v.name AS reviewer, r.prompt AS prompt,
       sum(CASE WHEN s.is_buggy AND r.verdict = 'BUG' THEN 1 ELSE 0 END) AS tp,
       sum(CASE WHEN s.is_buggy AND r.verdict <> 'BUG' THEN 1 ELSE 0 END) AS fn,
       sum(CASE WHEN NOT s.is_buggy AND r.verdict = 'BUG' THEN 1 ELSE 0 END) AS fp,
       sum(CASE WHEN NOT s.is_buggy AND r.verdict <> 'BUG' THEN 1 ELSE 0 END) AS tn,
       sum(CASE WHEN s.is_buggy IS NULL THEN 0.0 ELSE coalesce(r.cost_usd, 0.0) END) AS cost
"""
QUERY_CODE = """
MATCH (t:Task)<-[:SOLVES]-(s:Sample) WHERE t.benchmark <> 'local'  // feedback tasks: not part of the backtest
WITH t, s ORDER BY s.is_buggy, s.key
RETURN t.task_id AS task, collect(s.code)[0] AS code
"""
TASK_SIMS = """
CALL db.index.vector.queryNodes('sample_embedding', $n, $vector) YIELD node, score
MATCH (node)-[:SOLVES]->(t:Task) RETURN t.task_id AS task, max(score) AS sim
"""
COUNT_KEYS = ("tp", "fn", "fp", "tn", "cost")


def _pick(candidates: list[dict], f1_tolerance: float) -> str | None:
    picked = pick_reviewer(candidates, [c["reviewer"] for c in candidates], [], f1_tolerance)
    return picked[0] if picked else None


def _summary(t: dict, picks: int, differ: int) -> dict:
    buggy, correct = t["tp"] + t["fn"], t["fp"] + t["tn"]
    return {"f1": _f1(t["tp"], t["fn"], t["fp"]), "catch_rate": t["tp"] / buggy, "false_alarm_rate": t["fp"] / correct,
            "usd_per_call": t["cost"] / (buggy + correct), "n_buggy": buggy, "n_correct": correct,
            "tasks": picks, "differs_from_global": differ}


def _benchmark_only(query: str, adjudicated: bool = False) -> str:
    """The query without feedback tasks (feedback.py), so the backtest reproduces the published numbers.

    `adjudicated`: use the reviewed classes instead of the test label where there is one: a `reference_bug` sample is
    correct code (the test is wrong), `arguable` and `out_of_spec` samples are left out."""
    where = "t.benchmark <> 'local'"
    if adjudicated:
        query = query.replace("s.is_buggy", "(s.is_buggy AND coalesce(s.adjudication, '') <> 'reference_bug')")
        where += " AND NOT coalesce(s.adjudication, '') IN ['arguable', 'out_of_spec']"
    return query.replace("RETURN ", f"WHERE {where} RETURN ", 1)


def _totals(db, benchmark_only: bool = False, adjudicated: bool = False) -> dict[str, dict]:
    """Counts per candidate over every task."""
    totals: dict[str, dict] = {}
    for r in db.execute(_benchmark_only(TASK_COUNTS, adjudicated) if benchmark_only else TASK_COUNTS):
        tot = totals.setdefault(f"{r['reviewer']}/{r['prompt']}", dict.fromkeys(COUNT_KEYS, 0))
        for k in COUNT_KEYS:
            tot[k] += r[k]
    return totals


def _rates(t: dict) -> dict:
    return {"catch_rate": t["tp"] / max(t["tp"] + t["fn"], 1), "false_alarm_rate": t["fp"] / max(t["fp"] + t["tn"], 1)}


def _global_candidates(totals: dict[str, dict]) -> list[dict]:
    """Candidates ranked by F1 on the given counts (all tasks, or all but a held-out one)."""
    cands = []
    for name, t in totals.items():
        n = t["tp"] + t["fn"] + t["fp"] + t["tn"]
        if t["tp"]:
            cands.append({"reviewer": name, "f1": _f1(t["tp"], t["fn"], t["fp"]), "n": n, "usd_per_call": t["cost"] / n})
    return sorted(cands, key=lambda c: (-c["f1"], c["reviewer"]))


SAMPLE_COUNTS = """
MATCH (t:Task)<-[:SOLVES]-(s:Sample)<-[r:REVIEWED]-(v:Reviewer)
RETURN t.task_id AS task, s.key AS sample, v.name AS reviewer, r.prompt AS prompt,
       sum(CASE WHEN s.is_buggy AND r.verdict = 'BUG' THEN 1 ELSE 0 END) AS tp,
       sum(CASE WHEN s.is_buggy AND r.verdict <> 'BUG' THEN 1 ELSE 0 END) AS fn,
       sum(CASE WHEN NOT s.is_buggy AND r.verdict = 'BUG' THEN 1 ELSE 0 END) AS fp,
       sum(CASE WHEN NOT s.is_buggy AND r.verdict <> 'BUG' THEN 1 ELSE 0 END) AS tn,
       sum(CASE WHEN s.is_buggy IS NULL THEN 0.0 ELSE coalesce(r.cost_usd, 0.0) END) AS cost
"""
BASE_PROMPT = "neutral"  # every reviewer ran it on every dataset


def _paired(db, benchmark_only: bool = False,
            adjudicated: bool = False) -> dict[tuple[str, str], dict[str, tuple[dict, dict]]]:
    """(neutral candidate a, other candidate b) -> task -> (counts of a, counts of b) on the samples both reviewed."""
    per_sample: dict[str, dict[str, tuple[str, dict]]] = {}
    for r in db.execute(_benchmark_only(SAMPLE_COUNTS, adjudicated) if benchmark_only else SAMPLE_COUNTS):
        per_sample.setdefault(f"{r['reviewer']}/{r['prompt']}", {})[r["sample"]] = (r["task"], r)
    paired = {}
    for a, sa in per_sample.items():
        if not a.endswith("/" + BASE_PROMPT):
            continue
        for b, sb in per_sample.items():
            if b == a:
                continue
            by_task: dict[str, tuple[dict, dict]] = {}
            for sample in sa.keys() & sb.keys():
                task = sa[sample][0]
                ca, cb = by_task.setdefault(task, (dict.fromkeys(COUNT_KEYS, 0), dict.fromkeys(COUNT_KEYS, 0)))
                for k in COUNT_KEYS:
                    ca[k] += sa[sample][1][k]
                    cb[k] += sb[sample][1][k]
            paired[(a, b)] = by_task
    return paired


def paired_pick(totals: dict[str, dict], paired: dict, f1_tolerance: float,
                exclude_task: str | None = None) -> tuple[str, str] | None:
    """(candidate, reason). Base: among neutral candidates (all ran on every dataset), the `review` rule: best F1,
    cheapest within `f1_tolerance`. Any other candidate in `totals` replaces it only if, on the samples both
    reviewed (minus `exclude_task`), its F1 is more than `f1_tolerance` above the base's; the largest margin wins."""
    base = pick_reviewer(_global_candidates({n: t for n, t in totals.items() if n.endswith("/" + BASE_PROMPT)}),
                         [n for n in totals if n.endswith("/" + BASE_PROMPT)], [], f1_tolerance)
    if base is None:
        return None
    best, margin, reason = base[0], f1_tolerance, f"best {BASE_PROMPT} reviewer on all data: {base[1]}"
    for c in totals:
        if c == base[0] or (base[0], c) not in paired:
            continue
        ca, cb = dict.fromkeys(COUNT_KEYS, 0), dict.fromkeys(COUNT_KEYS, 0)
        for task, (ta, tb) in paired[(base[0], c)].items():
            if task != exclude_task:
                for k in COUNT_KEYS:
                    ca[k] += ta[k]
                    cb[k] += tb[k]
        fa, fc = _f1(ca["tp"], ca["fn"], ca["fp"]), _f1(cb["tp"], cb["fn"], cb["fp"])
        if fa is not None and fc is not None and fc - fa > margin:
            n = ca["tp"] + ca["fn"] + ca["fp"] + ca["tn"]
            best, margin = c, fc - fa
            reason = f"F1 {fc:.3f} vs {fa:.3f} for {base[0]} on the {n} samples both reviewed"
    return best, reason


def backtest(db, settings: list[tuple[int, float]], f1_tolerance: float = 0.02, baseline: str | None = None,
             adjudicated: bool = False) -> dict:
    """For every task T: route on the graph without T (query = T's first correct sample), and the global pick
    (paired_pick) on all tasks but T; both choose only among candidates that have calls on T. If route has no
    candidate with enough calls it falls back to the global pick. Both picks are scored on the samples of T that
    both reviewed (as paired_pick: candidates ran on different datasets). `settings`: (min_calls, prior_weight)
    pairs. Returns, per setting, pooled counts of the route picks and of the global picks on the same samples, and
    exact McNemar p-values (catch on buggy, false alarm on correct samples), Holm-adjusted over all settings.

    `baseline`: compare with this fixed candidate ("reviewer/prompt") instead of the global pick. `adjudicated`:
    score and pick on the reviewed classes instead of the test labels (see _benchmark_only)."""
    by_task: dict[str, dict[str, dict]] = {}
    for r in db.execute(_benchmark_only(TASK_COUNTS, adjudicated)):
        by_task.setdefault(r["task"], {})[f"{r['reviewer']}/{r['prompt']}"] = r
    on_sample: dict[str, dict[str, dict[str, dict]]] = {}  # task -> candidate -> sample -> counts
    for r in db.execute(_benchmark_only(SAMPLE_COUNTS, adjudicated)):
        on_sample.setdefault(r["task"], {}).setdefault(f"{r['reviewer']}/{r['prompt']}", {})[r["sample"]] = r
    totals, paired = _totals(db, True, adjudicated), _paired(db, True, adjudicated)
    if baseline and baseline not in totals:
        raise ValueError(f"unknown baseline {baseline!r}; choose from: {', '.join(sorted(totals))}")
    n_samples = db.execute("MATCH (s:Sample) RETURN count(s) AS n").single()["n"]

    zero = lambda: dict.fromkeys(COUNT_KEYS, 0)  # noqa: E731
    pooled = {st: {"route": zero(), "global": zero(), "tasks": 0, "differ": 0, "skipped": 0, "global_picks": Counter(),
                   "disc": {"catch": [0, 0], "false_alarm": [0, 0]}} for st in settings}
    for q in db.execute(QUERY_CODE):
        task, on_task = q["task"], by_task.get(q["task"], {})
        held_out = {name: {k: totals[name][k] - on_task[name][k] for k in COUNT_KEYS} for name in on_task}
        if baseline:
            g = baseline if baseline in on_task else None
        else:
            picked = paired_pick(held_out, paired, f1_tolerance, exclude_task=task)
            g = picked and picked[0]
        if g is None:
            continue

        sims = sorted((r for r in db.execute(_benchmark_only(TASK_SIMS), {"n": n_samples, "vector": embed(q["code"])})
                       if r["task"] != task), key=lambda r: (-r["sim"], r["task"]))
        rows = [{"task": s["task"], "sim": s["sim"], "reviewer": c.split("/", 1)[0], "prompt": c.split("/", 1)[1],
                 **{k: r[k] for k in COUNT_KEYS}}
                for s in sims for c, r in by_task.get(s["task"], {}).items() if c in on_task]
        prior = {name: _rates(t) for name, t in held_out.items()}
        for st in settings:
            p = _pick(rank_candidates(rows, st[0], prior, st[1]), f1_tolerance) or g
            sp, sg = on_sample[task][p], on_sample[task][g]
            common = sp.keys() & sg.keys()
            if not common:
                continue
            acc = pooled[st]
            for sample in common:
                for k in COUNT_KEYS:
                    acc["route"][k] += sp[sample][k]
                    acc["global"][k] += sg[sample][k]
                a, b = sp[sample], sg[sample]
                if a["tp"] + a["fn"] + a["fp"] + a["tn"] != 1 or b["tp"] + b["fn"] + b["fp"] + b["tn"] != 1:
                    acc["skipped"] += 1  # repeated calls on one sample: no single verdict to pair
                    continue
                route_flag, global_flag = bool(a["tp"] or a["fp"]), bool(b["tp"] or b["fp"])
                if route_flag != global_flag:  # discordant pair: [route only, global only]
                    acc["disc"]["catch" if a["tp"] + a["fn"] else "false_alarm"][0 if route_flag else 1] += 1
            acc["tasks"] += 1
            acc["differ"] += p != g
            acc["global_picks"][g] += 1
    tests = [(st, metric) for st in settings for metric in ("catch", "false_alarm")]
    p_adj = dict(zip(tests, holm([mcnemar_exact(*pooled[st]["disc"][m]) for st, m in tests])))
    return {st: {"route": _summary(a["route"], a["tasks"], a["differ"]), "global": _summary(a["global"], a["tasks"], 0),
                 "discordant": a["disc"], "skipped_samples": a["skipped"],
                 "global_picks": dict(a["global_picks"].most_common()),
                 "p_holm": {m: p_adj[(st, m)] for m in ("catch", "false_alarm")}}
            for st, a in pooled.items()}
