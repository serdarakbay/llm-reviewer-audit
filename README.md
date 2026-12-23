# llm-reviewer-audit

[![tests](https://github.com/serdarakbay/llm-reviewer-audit/actions/workflows/tests.yml/badge.svg)](https://github.com/serdarakbay/llm-reviewer-audit/actions/workflows/tests.yml)

**When an LLM reviewer says "BUG", does it know what the bug is?**

Many tools ask a second LLM to review code that a first LLM wrote. This project measures how good that second
opinion is: 5 reviewers (Claude, three Gemini models, a local Qwen), 1,167 code samples, 18,421 logged calls.

**Try it on your own project:** `try-repo` puts small bugs into a copy of your Python project, keeps those that your tests
catch, and shows which reviewer finds them, for the right reason, at what cost ([how](#try-reviewers-on-your-own-project)).

## Main finding: from weaker reviewers, a right verdict is often a lucky one

On 22 real bugs in model-written code, every `BUG` answer was graded: does it name the actual defect? An AI assistant
(Claude) confirmed the bugs by running the code and graded the answers; a second AI from another family agrees.

| reviewer (neutral prompt) | said `BUG` | right reason | partly right | wrong reason |
|---|---|---|---|---|
| Claude Sonnet 5.5 | 10 of 22 | **9** | 0 | 1 |
| Gemini 4 Argon | 8 of 22 | **7** | 1 | 0 |
| Gemini 3.8 Flash | 9 of 22 | **7** | 1 | 1 |
| Qwen 3.5 9B (local) | 15 of 22 | **4** | 2 | 9 |
| Gemini 3.5 Flash-Lite | 12 of 22 | **3** | 2 | 7 |

- Claude, Flash and Argon gave the right reason in **23 of 27** `BUG` verdicts; Flash-Lite and Qwen in **7 of 27**.
- Counted by verdict alone, Qwen looks like the best bug finder. Counted by reason, it is near the bottom.
- **8 of the 22 bugs** were named for the right reason by no reviewer ([list](docs/graph_insights.md)).

**Example** (`Mbpp/109`): for "count the odd values when rotating a binary string n times", the code reads
`s[(i + 1) % length]` instead of `s[i % length]`. All five reviewers say `BUG`, and all five point at the right line.
Claude, Flash and Argon name the wrong index. Flash-Lite says the code should read the whole rotated string as a
number, and Qwen says it should check the *first* character: both "caught" the bug without understanding it.

![results page: each reviewer's answers on the 22 bugs](docs/img/results_page.png)

**[Open the results page](https://serdarakbay.github.io/llm-reviewer-audit/)**: every bug, its code and every answer.

**Limits of this finding:** 22 bugs is a small number, and the reviewers judged the same bugs, so the 27 + 27 verdicts
are not independent. The grader, Claude, is also the reviewer with the most right reasons, and LLM judges can favour their
own model family. So Gemini Argon graded the same
answers blind, under rules fixed before the run: right reasons are then 25 of 27 against 8 of 27, and all Claude answers keep their grade
([second grading](docs/second_grading.md)). Both graders are AIs; no person has checked the grades yet. The strong / weak grouping was made after seeing the results. Read it
as counts, not as rates that hold in general. Every grade is in
[docs/right_reason_review.md](docs/right_reason_review.md); `python -m reviewbench graph query right_reason` prints
the table.

**Second set, weaker writer, same pattern.** On 24 real bugs written by Flash-Lite, Claude, Flash and Argon gave the right
reason in 56 of 57 `BUG` verdicts, Flash-Lite and Qwen in 5 of 22. The grader is the same. These bugs are easier and were added
later, so they are [counted separately](docs/results.md#a-weaker-writer-gemini-flash-lite-natural_mbpp_lite_v1).

## Related work

That a correct verdict can rest on a wrong reason is known. This project is a small check of it on model-written Python,
with every answer and grade published.

- [SecLLMHolmes, 2023](https://arxiv.org/abs/2312.12575): eight LLMs asked about security bugs often gave incorrect or
  unfaithful reasoning.
- [DREA, 2026](https://arxiv.org/abs/2607.13439): 26–55% of the correct vulnerability reports rest on a flawed rationale.
- [RTLReviewBench, 2026](https://arxiv.org/abs/2611.21678): LLM reviewers of Verilog often reject correct code, and some of
  their correct "buggy" verdicts rest on false claims.
- [Are LLMs Reliable Code Reviewers?, 2026](https://arxiv.org/abs/2603.00539): LLMs often call correct code wrong, and asking for
  explanations can make it worse.

## Other findings

1. **A failing test is not always a bug.** Of 106 model-written MBPP+ solutions that fail their tests, only 20 are real
   bugs on review (the other 2 of the 22 come from HumanEval+). In the others the test itself is wrong or checks something the task never states.
2. **On injected bugs, false alarms separate the reviewers, not catches.** Strong reviewers catch 91–100% of injected bugs on every set,
   but flag 10–45% of the correct code. Some of those flags are real defects in the reference solutions.
3. **No same-model effect detected.** Claude and Gemini Flash were not visibly worse or better on their own code, but
   10 real bugs per writer cannot rule an effect out.
4. **Prompt tricks gave no clear improvement:** an adversarial prompt, an "edge cases first" prompt and 7 personas. Asking
   Qwen for the reason before the verdict did not change how often its reason is right (7 of 44 bugs either way).
5. **A larger open model explains better, but is not close to the strong ones.** Qwen 3.8 27B names 11 of 44 real bugs, Qwen
   3.5 9B names 7, Claude and Argon 27 and 28 ([details](docs/results.md#a-larger-open-model-qwen-38-27b)).
6. **Picking a reviewer per file did not pay off.** A graph-based router (`route`) looked half as expensive at first.
   It was not better or cheaper than always using one good reviewer, so
   [that claim is withdrawn](docs/graph.md#route-which-reviewer-for-this-code).

## Decisions, and why

| Decision | Why |
|---|---|
| Grade the reason, not only the verdict | By verdict Qwen 9B looks like the best bug finder (15 of 22). By reason it finds 4. |
| Check every failing solution before calling it a bug | Only 20 of 106 failing MBPP+ solutions had a real bug. Test labels alone would have measured the tests. |
| Change one spot in the original source text | The buggy and the correct version differ on one line, so a reviewer cannot tell them apart by style. |
| Compare reviewers on the same samples, with adjusted p-values | Small sets make lucky differences likely. Several gaps that looked real did not survive. |
| Add a second grader from another model family | The first grader, Claude, is also a reviewer. All its own answers kept their grade. |
| Withdraw the `route` claim | A fairer baseline showed that always using one good reviewer is as good and as cheap. |

**What this suggests for daily use:** take a strong model. Gemini 4 Argon had the fewest false alarms on the two harder sets, and
its reasons were almost always right. A 9B local model costs nothing, but its `BUG` needs a second look.

## Results at a glance

Neutral prompt, injected bugs. FA = false alarm: correct code flagged as buggy.

| reviewer | HumanEval (`samples_v1`) | MBPP+ (`samples_v2`) | BigCodeBench (`samples_v3`) | USD per call (v2 · v3) |
|---|---|---|---|---|
| Claude Sonnet 5.5 | F1 0.952 · FA 10% | F1 0.841 · FA 25% | F1 0.876 · FA 27% | 0.0072 · 0.0109 (list price) |
| Gemini 4 Argon | F1 0.952 · FA 10% | F1 0.887 · FA 18% | F1 0.911 · FA 19% | 0.0013 (half of today's price) · 0.0055 |
| Gemini 3.8 Flash | F1 0.939 · FA 13% | F1 0.840 · FA 30% | F1 0.812 · FA 45% | 0.0019 · 0.0022 |
| Gemini 3.5 Flash-Lite | F1 0.857 · FA 28% | F1 0.764 · FA 45% | F1 0.776 · FA 55% | 0.0003 · 0.0005 |
| Qwen 3.5 9B (local) | F1 0.816 · FA 35% | F1 0.744 · FA 61% | F1 0.700 · FA 79% | 0 · 0 |

![writer x reviewer: real bugs flagged and right reasons](docs/img/writer_reviewer_matrix.png)

Confidence intervals, significance tests and every table: [docs/results.md](docs/results.md).

## How it works

1. **Injected bugs:** one small change (e.g. `<` to `<=`) is spliced into a correct solution, and kept only if the tests
   then fail. The buggy and the correct version differ only on that line.
2. **Real bugs:** Claude and Gemini Flash solve benchmark tasks; an AI assistant (Claude) checks why a solution
   fails its tests.
3. **Review:** the reviewer sees only the task and the numbered code, never the tests, and answers
   `{"verdict": "BUG"|"OK", "line": ..., "explanation": ...}`. An unreadable answer counts as `PARSE_ERROR`, not `OK`.
4. **Scoring:** Wilson 95% intervals on every rate; reviewers are compared on the same samples with an exact McNemar
   test, Holm-adjusted for the number of comparisons.

Details, all commands and the project layout: [docs/method.md](docs/method.md).

## Try reviewers on your own project

Published scores do not carry over: the same reviewer flagged 13%, 30% and 45% of the correct code on three sets. So measure on
your code. You need Python 3.11+, git and a Python project whose tests pass.

```
pip install git+https://github.com/serdarakbay/llm-reviewer-audit
reviewbench try-repo path/to/project --bugs 20                                          # makes the bugs, no model, no key
reviewbench try-repo path/to/project --reviewers gemini,claude --judge gemini-argon     # reviews them (asks first, with a cost estimate)
```

1. It copies the project (without `.env`, `.git` and environments) and runs your tests there. Your files are never changed.
2. It changes one spot in one function at a time and keeps the change if your tests fail.
3. Each reviewer sees the original and the buggy version of the function, with the signatures it uses, never the tests.
4. The judge, which knows the injected change, grades whether each `BUG` names it. Take a judge from another model family.

`reviewer-trial/report.md` has the table, every bug with every answer, and the flags on your unchanged code: some of those may be
real bugs that your tests miss.

**Example:** 12 bugs in [toolz](https://github.com/pytoolz/toolz), made in 40 seconds, with Gemini 4 Argon as judge ([full report](docs/example_try_repo.md)):

| reviewer | said `BUG` on a bug | right reason | said `BUG` on unchanged code | cost |
|---|---|---|---|---|
| Claude Sonnet 5.5 | 11 of 12 | **11** | 0 of 12 | $0.17 (list price) |
| Gemini 3.8 Flash | 11 of 12 | **11** | 2 of 12 | $0.05 |
| Gemini 3.5 Flash-Lite | 11 of 12 | **8** | 4 of 12 | $0.01 |
| Qwen 3.5 9B (local) | 11 of 12 | not judged | 9 of 12 | $0 |

By catches alone all four look the same. The judge cost another $0.21.

Keys go into `.env` in `~/.reviewbench` (or in a checkout of this repository), e.g. `GEMINI_API_KEY=...`. `reviewbench ui` adds any model with an
OpenAI-compatible API. **Limits:** Python only; injected bugs are easier than real ones; with 20 bugs only large differences mean
anything; the changed code really runs, so do not use it on tests that touch real services.

## Reproduce the benchmark

Windows PowerShell, Python 3.11+. The install takes a few minutes. These commands need no API key:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m pytest -q
python -m reviewbench graph query right_reason     # the main table, from the published data
python -m reviewbench report results\samples-v2 --out results\smoke-report   # rebuild a result table from the logged calls
```

**Compare models in the browser.** `ui` opens a page on your own computer: paste code, or load one of the 22 real bugs,
tick the models and read their answers side by side.

```powershell
python -m reviewbench ui
```

"Add your own model" takes any service or local server with an OpenAI-compatible API. Keys stay in `.env` on your
computer: the page asks only for the variable's name, and each key is sent only to that model's provider.

**Measure your own model** on the benchmark: [docs/method.md](docs/method.md#measuring-your-own-model).

**Review a git change.** `review-diff` reviews each changed function and exits 1 on a bug or if a review failed, so it
works as a pre-commit hook.

An earlier part of the project, the review graph with `route`, `search` and an MCP server, is kept in [docs/graph.md](docs/graph.md)
as a documented negative result.

## Known limitations

- Injected bugs are small and synthetic, HumanEval functions are short, and both HumanEval and MBPP may be in the models' training data.
- Samples are few (92–300 per set, 22 real bugs); intervals are next to the rates in the results.
- "Correct" means "passes the tests". Some reference solutions are wrong, so some false alarms are real findings.
- Few prompts were tested, and results can depend on their wording. Not every reviewer ran every prompt.
- Reviewers do not run under identical settings (thinking level, temperature).
- Three writer models. Which failures are real bugs, and which reasons are right, was judged by an AI (Claude), not a person.

Full list: [docs/method.md](docs/method.md#known-limitations).

## Credits and license

Claude Code (Anthropic) was used as a coding assistant. The project was called review-bench until December
2026; the Python package is still `reviewbench`. It began with a [2-minute demo video](https://youtu.be/s-okHGpPD0M)
and a [Devpost entry](https://devpost.com/software/review-bench) about the graph layer; where they claim that `route`
halves the cost, this README replaces them.

MIT, see [LICENSE](LICENSE). The personas in `prompts/personas/` come from three public MIT-licensed agent collections
(The Agency, wshobson/agents, VoltAgent; [texts and licenses](prompts/personas/LICENSES.md),
[results](docs/results.md#persona-results-role-prompts-from-popular-claude-code-agents)). HumanEval, MBPP+ and
BigCodeBench samples keep their datasets' licenses.
