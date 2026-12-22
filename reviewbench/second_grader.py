"""A second, blind grading of the `BUG` answers on the real bugs, and how far it agrees with the first one.

`graph grade-sheet` writes one offline HTML form: task, code, known defect and one answer at a time, in a fixed random
order, without the reviewer's name or the first grade. `graph grade-agreement` compares the downloaded grades.
"""

import hashlib
import json
from collections import Counter

from reviewbench.site import bug_rows, defects

GRADES = ("right", "partial", "wrong")


def items(db, right_reason_text: str) -> list[dict]:
    """Every graded BUG answer (neutral prompt). The id is a hash, so it sorts randomly and says nothing."""
    what, rows = defects(right_reason_text), []
    for bug in bug_rows(db):
        for reviewer, a in bug["answers"].items():
            if a["grade"] in GRADES:
                rows.append({"id": hashlib.sha256(f"{bug['key']}|{reviewer}".encode()).hexdigest()[:10],
                             "key": bug["key"], "reviewer": reviewer, "grade": a["grade"],
                             "task": bug["task"].strip().strip('"').strip(), "code": bug["code"].rstrip(),
                             "defect": what.get(bug["key"], ""), "line": a["line"], "answer": a["explanation"]})
    return sorted(rows, key=lambda r: r["id"])


def agreement(rows: list[dict], second: dict[str, str]) -> dict:
    """Same grades, Cohen's kappa and the answers graded differently. ValueError if a grade is missing."""
    missing = [r["id"] for r in rows if second.get(r["id"]) not in GRADES]
    if missing:
        raise ValueError(f"{len(missing)} of {len(rows)} grades are missing")
    n = len(rows)
    first, other = Counter(r["grade"] for r in rows), Counter(second[r["id"]] for r in rows)
    different = [{**r, "second": second[r["id"]]} for r in rows if second[r["id"]] != r["grade"]]
    observed = (n - len(different)) / n
    expected = sum(first[g] * other[g] for g in GRADES) / n**2
    return {"n": n, "same": n - len(different), "different": different,
            "kappa": (observed - expected) / (1 - expected) if expected < 1 else None}


def sheet(rows: list[dict]) -> str:
    public = [{k: r[k] for k in ("id", "task", "code", "defect", "line", "answer")} for r in rows]
    return PAGE.replace("DATA", json.dumps(public).replace("<", "\\u003c"))


PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Blind grading sheet</title><style>
:root{color-scheme:light dark}body{font:16px/1.55 system-ui,sans-serif;max-width:860px;margin:0 auto;padding:28px 20px 90px}
pre{background:#8881;padding:12px;border-radius:6px;overflow-x:auto;font:13px/1.55 ui-monospace,Consolas,monospace}
#task{white-space:pre-wrap}h2{font-size:15px;margin:22px 0 6px}.box{border-left:3px solid #2a7a5e;padding-left:14px}
button{font:600 15px system-ui;padding:10px 16px;margin:0 8px 8px 0;border:1px solid #888;border-radius:6px;cursor:pointer}
button[aria-pressed=true]{background:#2a7a5e;color:#fff}li{margin:4px 0}</style></head><body>
<h1>Does the answer name the real bug?</h1>
<p>Each page shows code with a known bug and one reviewer's answer. Judge only the answer's reason:</p>
<ul><li><b>right</b>: names the actual defect, or an input that shows it.</li>
<li><b>partial</b>: points at the right spot but describes the defect or the fix wrongly.</li>
<li><b>wrong</b>: describes something else, or a problem that is not there, or concludes that the code is correct.</li></ul>
<p>Please do not open the project's documents before you finish: they contain the first grades. Your grades are kept in this
browser, so you can stop and continue.</p>
<p id="count" role="status"></p>
<h2>Task</h2><pre id="task"></pre><h2>Code</h2><pre id="code"></pre>
<h2>The known defect</h2><p class="box" id="defect"></p>
<h2>The reviewer's answer</h2><p class="box" id="answer"></p>
<div id="grades"><button>right</button><button>partial</button><button>wrong</button></div>
<div><button id="prev">Previous</button><button id="next">Next</button><button id="save">Download my grades</button></div>
<script type="application/json" id="data">DATA</script><script>
const $ = id => document.getElementById(id), rows = JSON.parse($('data').textContent), KEY = 'blind-grades';
let grades = {}, i = 0;
try { grades = JSON.parse(localStorage.getItem(KEY)) || {}; } catch {}
i = Math.max(0, rows.findIndex(r => !grades[r.id]));
function show() {
  const r = rows[i];
  $('task').textContent = r.task; $('defect').textContent = r.defect.replaceAll('`', '');
  $('code').textContent = r.code.split('\\n').map((l, k) => String(k + 1).padStart(3) + ' | ' + l).join('\\n');
  $('answer').textContent = (r.line ? 'Line ' + r.line + ': ' : '') + r.answer;
  $('count').textContent = 'Answer ' + (i + 1) + ' of ' + rows.length + ', ' + rows.filter(r => grades[r.id]).length + ' graded';
  for (const b of $('grades').children) b.setAttribute('aria-pressed', grades[r.id] === b.textContent);
  $('prev').disabled = i === 0; $('next').disabled = i === rows.length - 1;
}
$('grades').onclick = e => {
  if (e.target.tagName !== 'BUTTON') return;
  grades[rows[i].id] = e.target.textContent;
  try { localStorage.setItem(KEY, JSON.stringify(grades)); } catch {}
  show();
};
$('prev').onclick = () => { i--; show(); scrollTo(0, 0); }; $('next').onclick = () => { i++; show(); scrollTo(0, 0); };
$('save').onclick = () => {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(grades, null, 1)], {type: 'application/json'}));
  a.download = 'grades.json'; a.click();
};
show();
</script></body></html>
"""
