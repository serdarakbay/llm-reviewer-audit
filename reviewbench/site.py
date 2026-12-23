"""`graph site`: the results page. One self-contained HTML file (no script, no external files) from the review graph:
the finding, three worked cases, and every real bug with its code and each reviewer's answer. Neutral prompt only."""

import re
from html import escape

from reviewbench.graph import SECTIONS, WRITER_DATASET
from reviewbench.insights import NEUTRAL, WRITER_BUGS

REPO = "https://github.com/serdarakbay/llm-reviewer-audit"
REVIEWERS = {"claude": "Claude Sonnet 5.5", "gemini-argon": "Gemini 4 Argon", "gemini": "Gemini 3.8 Flash",
             "ollama": "Qwen 3.5 9B (local)", "gemini-lite": "Gemini 3.5 Flash-Lite"}
GRADES = {"right": "right reason", "partial": "partly right", "wrong": "wrong reason", "missed": "did not flag it"}
CASES = [  # sample key, title, why it is shown, failing input (from docs/natural_mbpp*_review.md)
    ("natural_mbpp_v1:Mbpp/109#natural", "Same verdict, different understanding",
     "All five reviewers say BUG. Only three of them know why.",
     "`('10000100110011', 3)` returns `0`, the right answer is `1`"),
    ("natural_mbpp_gemini_v1:Mbpp/244#natural", "A strong reviewer can be lucky too",
     "Claude is the only one to say BUG here, and its reason is not the defect.",
     "`3.14` raises `TypeError`, the right answer is `4`"),
    ("natural_mbpp_v1:Mbpp/792#natural", "The bug nobody saw", "All five reviewers approve this code.",
     "`[2, 3, [4, [5, …]]]` returns `3`, but only one element is a list"),
]
ROWS = f"""
MATCH (w:Writer)-[:WROTE]->(s:Sample)-[:SOLVES]->(t:Task), (s)<-[r:REVIEWED]-(v:Reviewer)
WHERE s.adjudication IN $bugs AND {NEUTRAL}
RETURN s.key AS key, s.sample_id AS sample, w.name AS writer, t.prompt AS task, s.code AS code, v.name AS reviewer,
       r.verdict AS verdict, r.reported_line AS line, r.explanation AS explanation, r.right_reason AS grade
"""


def defects(text: str) -> dict[str, str]:
    """Sample key -> what is wrong with the code, from the `defect` column of docs/right_reason_review.md."""
    found, writer = {}, None
    for line in text.splitlines():
        if line.startswith("## "):
            writer = next((v[0] for k, v in SECTIONS.items() if line.startswith(k)), None)
        m = re.match(r"\| ((HumanEval|Mbpp)/\d+) \| ([^|]{2,}) \|", line)
        if writer and m:
            found.setdefault(f"{WRITER_DATASET[writer][m.group(2)]}:{m.group(1)}#natural", m.group(3).strip())
    return found


def bug_rows(db) -> list[dict]:
    """One dict per real bug with every reviewer's answer; the bugs fewest reviewers named come first."""
    bugs: dict[str, dict] = {}
    for r in db.execute(ROWS, {"bugs": WRITER_BUGS}):
        bug = bugs.setdefault(r["key"], {k: r[k] for k in ("key", "sample", "writer", "task", "code")} | {"answers": {}})
        bug["answers"][r["reviewer"]] = {
            "grade": (r["grade"] or "not graded") if r["verdict"] == "BUG" else "missed",
            "verdict": r["verdict"], "line": r["line"], "explanation": r["explanation"] or ""}
    count = lambda b, g: sum(a["grade"] == g for a in b["answers"].values())  # noqa: E731
    return sorted(bugs.values(), key=lambda b: (count(b, "right"), -count(b, "missed"), b["key"]))


STYLE = """
:root{color-scheme:light dark;--bg:#fbfaf7;--card:#fff;--ink:#1d1f21;--ink2:#5d6166;--line:#dedbd3;--right:#1f6f54;
--partial:#b7791f;--wrong:#b3392f;--code:#f3f1ea}
@media (prefers-color-scheme:dark){:root{--bg:#141516;--card:#1c1e20;--ink:#ebe9e4;--ink2:#a3a5a8;--line:#34373a;
--right:#5cc09a;--partial:#e0aa4e;--wrong:#ef7d70;--code:#111213}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.6 Georgia,'Times New Roman',serif}
main{max-width:900px;margin:0 auto;padding:56px 20px 80px}h1{font-size:clamp(30px,5vw,46px);line-height:1.12;margin:0 0 18px;
text-wrap:balance}h2{font-size:26px;line-height:1.25;margin:64px 0 10px}h3{font-size:20px;margin:0 0 4px}
p{max-width:68ch;margin:0 0 14px}a{color:inherit}.lead{font-size:20px}.dim{color:var(--ink2)}
.ui,table,summary,.answers{font-family:system-ui,sans-serif;font-size:14px;line-height:1.5}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;margin:22px 0 10px}
td,th{padding:9px 14px 9px 0;text-align:left;border-bottom:1px solid var(--line);white-space:nowrap}
th{color:var(--ink2);font-weight:500}td.num{font-variant-numeric:tabular-nums}
i.m{display:inline-block;width:13px;height:13px;margin-right:4px;border-radius:50%;vertical-align:-1px;border:2px solid}
i.right{background:var(--right);border-color:var(--right)}i.partial{border-color:var(--partial);
background:linear-gradient(90deg,var(--partial) 50%,transparent 50%)}i.wrong{border-color:var(--wrong)}
i.missed{border-color:var(--line);width:7px;height:7px;margin:0 7px 0 3px;vertical-align:2px;background:var(--line)}
.key span{margin-right:18px;white-space:nowrap}
.case{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:22px 24px;margin:22px 0}
pre{background:var(--code);border-radius:6px;padding:12px 14px;overflow-x:auto;font:13px/1.55 ui-monospace,Consolas,monospace;
margin:10px 0 16px}pre.task{white-space:pre-wrap;overflow-wrap:anywhere}pre b{color:var(--ink2);font-weight:400;user-select:none}code{font:0.88em ui-monospace,Consolas,monospace}
.answers{margin:0;padding:0;list-style:none}.answers li{padding:9px 0;border-top:1px solid var(--line);overflow-wrap:anywhere}
.answers .tag{color:var(--ink2)}details.bug{border-bottom:1px solid var(--line)}
summary{cursor:pointer;padding:12px 0;display:flex;gap:14px;align-items:baseline;flex-wrap:wrap}
summary .what{flex:1 1 280px}summary:focus-visible,a:focus-visible{outline:2px solid var(--right);outline-offset:3px}
details.bug>div{padding:4px 0 22px}
"""


def _md(text: str) -> str:
    """Escaped text with `code` spans."""
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", escape(text))


def _mark(grade: str, who: str = "") -> str:
    label = escape(f"{who}: {GRADES.get(grade, grade)}" if who else GRADES.get(grade, grade))
    return f'<i class="m {escape(grade)}" role="img" aria-label="{label}" title="{label}"></i>'


def _body(bug: dict) -> str:
    """Task, numbered code and every reviewer's answer."""
    code = "\n".join(f"<b>{i:>3}</b>  {escape(line)}" for i, line in enumerate(bug["code"].rstrip().splitlines(), 1))
    items = []
    for v, name in REVIEWERS.items():
        a = bug["answers"].get(v)
        if not a:
            continue
        said = "said OK" if a["verdict"] == "OK" else "gave no readable answer" if a["verdict"] != "BUG" else (
            GRADES.get(a["grade"], a["grade"]) + (f", line {a['line']}" if a["line"] else ""))
        text = f"<br>{escape(a['explanation'])}" if a["verdict"] == "BUG" else ""
        items.append(f'<li>{_mark(a["grade"])}<strong>{escape(name)}</strong> <span class="tag">{escape(said)}</span>'
                     f"{text}</li>")
    return (f'<p class="ui dim">Task given to the writer</p><pre class="task">{escape(bug["task"].strip().strip(chr(34)).strip())}</pre>'
            f'<p class="ui dim">Code by {escape(bug["writer"])}</p><pre>{code}</pre>'
            f'<ul class="answers">{"".join(items)}</ul>')


def _tool(example: str) -> str:
    """The `try-repo` section with the table of docs/example_try_repo.md; empty without that report."""
    rows = re.findall(r"^\| ([a-z-]+) \| (\d+/\d+) \| (\d+/\d+) \| (\d+/\d+) \|", example, re.M)
    if not rows:
        return ""
    body = "".join(f"<tr><td>{escape(REVIEWERS.get(v, v))}</td>" + "".join(
        f'<td class="num">{"<strong>" if i == 1 else ""}{x.replace("/", " of ")}{"</strong>" if i == 1 else ""}</td>'
        for i, x in enumerate(cells)) + "</tr>" for v, *cells in rows)
    return f"""<h2 id="try">Try it on your own project</h2>
<p>Published scores may not hold for your code. <code>try-repo</code> puts small bugs into a copy of a Python project, keeps
those that its tests catch, and asks each reviewer to review them. A judge model, which knows the change, grades the reasons.</p>
<pre>pip install git+{REPO}
reviewbench try-repo path/to/project --reviewers gemini,claude --judge gemini-argon</pre>
<p>On the open-source library toolz, three models found the same number of bugs. The reasons and the false alarms tell
them apart:</p>
<div class="scroll"><table><tr><th>Reviewer</th><th>Said BUG on a bug</th><th>Right reason</th><th>Said BUG on unchanged code</th></tr>
{body}</table></div>
<p class="dim">Twelve injected bugs, which are easier than real ones, and Gemini 4 Argon as judge.
<a href="{REPO}/blob/master/docs/example_try_repo.md">Full report</a> &middot;
<a href="{REPO}#try-reviewers-on-your-own-project">how it works and its limits</a></p>
"""


def page(db, right_reason_text: str, example: str = "") -> str:
    bugs, what = bug_rows(db), defects(right_reason_text)
    by_key = {b["key"]: b for b in bugs}
    n, nobody = len(bugs), sum(all(a["grade"] != "right" for a in b["answers"].values()) for b in bugs)
    rows = []
    for v, name in REVIEWERS.items():
        grades = sorted((b["answers"][v]["grade"] for b in bugs if v in b["answers"]),
                        key=lambda g: list(GRADES).index(g) if g in GRADES else 9)
        said = sum(g != "missed" for g in grades)
        rows.append(f"<tr><td>{escape(name)}</td><td>{''.join(_mark(g) for g in grades)}</td>"
                    f'<td class="num">{said}</td><td class="num"><strong>{grades.count("right")}</strong></td></tr>')
    cases = [f'<section class="case"><h3>{escape(title)}</h3><p>{escape(why)}</p>'
             f"<p><strong>The defect:</strong> {_md(what.get(key, ''))}. {_md(fails)}.</p>{_body(by_key[key])}</section>"
             for key, title, why, fails in CASES if key in by_key]
    listing = []
    for b in bugs:
        marks = "".join(_mark(b["answers"][v]["grade"], name) for v, name in REVIEWERS.items() if v in b["answers"])
        listing.append(f'<details class="bug"><summary><span>{marks}</span><span class="what">'
                       f'{_md(what.get(b["key"], b["sample"]))}</span><span class="dim">'
                       f'{escape(b["sample"].split("#")[0])}, by {escape(b["writer"])}</span></summary>'
                       f"<div>{_body(b)}</div></details>")
    key = "".join(f"<span>{_mark(g)}{label}</span>" for g, label in GRADES.items())
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>llm-reviewer-audit: does the reviewer know what the bug is?</title>
<meta name="description" content="Five LLM reviewers, {n} real bugs in model-written code: how often BUG comes with the right reason.">
<style>{STYLE}</style></head><body><main>
<h1>When an LLM reviewer says &ldquo;BUG&rdquo;, does it know what the bug is?</h1>
<p class="lead">Five models reviewed the same {n} pieces of model-written code, each with a real bug. Every
&ldquo;BUG&rdquo; answer was then checked: does it name the actual defect?{' You can <a href="#try">run a similar test on your own project</a>.' if example else ""}</p>
<div class="scroll"><table><tr><th>Reviewer</th><th>Its answers on the {n} bugs</th><th>Said BUG</th><th>Right reason</th></tr>
{"".join(rows)}</table></div>
<p class="ui key">{key}</p>
<p>{nobody} of the {n} bugs were named for the right reason by no reviewer.</p>
<p class="dim">Read these as counts, not general rates: {n} bugs is a small number, all reviewers judged the same bugs, and
the grader was an AI (Claude), which is also one of the five reviewers. A second
AI (Gemini Argon, another of the five) graded the same answers blind and agreed on 46 of 54
(<a href="{REPO}/blob/master/docs/second_grading.md">second grading</a>); no person has checked the grades yet. Only bugs are shown here; the reviewers also flag correct code
(<a href="{REPO}/blob/master/docs/results.md">false alarms and all tables</a>).</p>
{_tool(example)}<h2>Three cases</h2>
{"".join(cases)}
<h2>All {n} bugs</h2>
<p>The bugs that fewest reviewers understood come first. Open one to read the code and every answer. Marks follow the
order of the table above.</p>
{"".join(listing)}
<h2>How it was measured</h2>
<p>Two models each solved the same coding tasks. An AI assistant (Claude) read the solutions that failed the tests one by one, because a failing
test is often the test&rsquo;s own mistake; only real bugs were kept. The reviewers saw the task and the code, never the
tests or the label.</p>
<p><a href="{REPO}">Code, data and every logged call</a> &middot;
<a href="{REPO}/blob/master/docs/right_reason_review.md">all grades</a> &middot;
<a href="{REPO}/blob/master/docs/method.md">method</a></p>
</main></body></html>
"""
