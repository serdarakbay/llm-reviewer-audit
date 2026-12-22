"""The right-reason grades of the Flash-Lite set (docs/right_reason_review.md) must match the logged calls."""

import json
import re
from collections import Counter

from reviewbench.config import ROOT
from reviewbench.graph import REVIEWER_ABBR

HEADING = "## Gemini Flash-Lite as writer"
LABEL = {"Claude Sonnet 5.5": "claude", "Gemini 4 Argon": "gemini-argon", "Gemini 3.8 Flash": "gemini",
         "Gemini 3.5 Flash-Lite (same model as the writer)": "gemini-lite", "Qwen 3.5 9B (local)": "ollama"}


def _tables():
    section = (ROOT / "docs/right_reason_review.md").read_text(encoding="utf-8").split(HEADING)[1].split("\n## ")[0]
    return [[c.strip().strip("*") for c in line.strip("|").split("|")] for line in section.splitlines()
            if line.startswith("|")]


def test_every_grade_belongs_to_a_bug_verdict_and_the_totals_add_up():
    adj = json.loads((ROOT / "docs/natural_mbpp_lite_v1_adjudication.json").read_text(encoding="utf-8"))
    bugs = {k for k, v in adj.items() if v == "gemini_bug"}
    said = {}
    for line in (ROOT / "results/natural-mbpp-lite-v1/calls.jsonl").open(encoding="utf-8"):
        c = json.loads(line)
        if not c["error"]:
            said[c["reviewer"], c["sample_id"]] = c["verdict"] == "BUG"

    rows = _tables()
    head = next(r for r in rows if r[0] == "sample")
    cases = [r for r in rows if re.fullmatch(r"Mbpp/\d+", r[0])]
    assert {f"{r[0]}#natural" for r in cases} == bugs and len(cases) == 24
    totals = {r: Counter() for r in LABEL.values()}
    for row in cases:
        for name, grade in list(zip(head, row))[2:]:
            reviewer = REVIEWER_ABBR[name.split()[0]]
            assert (grade != ".") == said[reviewer, f"{row[0]}#natural"], (row[0], reviewer)
            totals[reviewer][grade] += 1
    summary = {LABEL[r[0]]: [int(x) for x in r[1:5]] for r in rows if r[0] in LABEL}
    assert summary == {r: [24 - t["."], t["R"], t["P"], t["W"]] for r, t in totals.items()}
