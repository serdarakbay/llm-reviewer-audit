# review-bench

[![tests](https://github.com/serdarakbay/review-bench/actions/workflows/tests.yml/badge.svg)](https://github.com/serdarakbay/review-bench/actions/workflows/tests.yml)

**When an LLM reviewer says "BUG", does it know what the bug is?**

Many tools ask a second LLM to review code that a first LLM wrote. This project measures how good that second
opinion is: 5 reviewers (Claude, three Gemini models, a local Qwen), 1,167 code samples, 17,547 logged calls.

## Main finding: a right verdict is often a lucky one

On 22 real bugs in model-written code, each confirmed by hand, every `BUG` answer was read and graded by hand: does it name
the actual defect?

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

**Limits of this finding:** 22 bugs is a small number, and the reviewers judged the same bugs, so the 27 + 27 verdicts
are not independent. One person did the grading. The strong / weak grouping was made after seeing the results. Read it
as counts, not as rates that hold in general. Every grade is in
[docs/right_reason_review.md](docs/right_reason_review.md); `python -m reviewbench graph query right_reason` prints
the table.

**Second set, weaker writer, same pattern.** Gemini Flash-Lite wrote the same tasks and made 24 real bugs. Here an AI
assistant (Claude, also one of the reviewers) classed the bugs and graded the answers, not a person, so this is weaker
evidence and is counted separately:

| reviewer (neutral prompt) | said `BUG` | right reason | partly right | wrong reason |
|---|---|---|---|---|
| Gemini 4 Argon | 21 of 24 | **21** | 0 | 0 |
| Claude Sonnet 5.5 | 18 of 24 | **18** | 0 | 0 |
| Gemini 3.8 Flash | 18 of 24 | **17** | 0 | 1 |
| Qwen 3.5 9B (local) | 16 of 24 | **3** | 6 | 7 |
| Gemini 3.5 Flash-Lite (wrote the code) | 6 of 24 | **2** | 2 | 2 |

These bugs are easier: 10 of the 24 break the example given in the task, and Claude, Flash and Argon named all 10.
Qwen named 1 of them. [All tables](docs/results.md#a-weaker-writer-gemini-flash-lite-natural_mbpp_lite_v1).

## Other findings

1. **A failing test is not always a bug.** Of 106 model-written MBPP+ solutions that fail their tests, only 20 are real
   bugs on manual review. In the others the test itself is wrong or checks something the task never states.
2. **False alarms separate the reviewers, not catches.** Strong reviewers catch 91–100% of injected bugs on every set,
   but flag 10–45% of the correct code. Some of those flags are real defects in the reference solutions.
3. **No same-model effect detected.** Claude and Gemini Flash were not visibly worse or better on their own code, but
   10 real bugs per writer cannot rule an effect out.
4. **Prompt tricks gave no clear improvement:** an adversarial prompt, an "edge cases first" prompt and 7 personas.
5. **Picking a reviewer per file did not pay off.** A graph-based router (`route`) looked half as expensive at first.
   It was not better or cheaper than always using one good reviewer, so
   [that claim is withdrawn](docs/graph.md#route-which-reviewer-for-this-code).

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
2. **Real bugs:** Claude and Gemini Flash solve benchmark tasks; solutions that fail the tests are checked by hand.
3. **Review:** the reviewer sees only the task and the numbered code, never the tests, and answers
   `{"verdict": "BUG"|"OK", "line": ..., "explanation": ...}`. An unreadable answer counts as `PARSE_ERROR`, not `OK`.
4. **Scoring:** Wilson 95% intervals on every rate; reviewers are compared on the same samples with an exact McNemar
   test, Holm-adjusted for the number of comparisons.

Details, all commands and the project layout: [docs/method.md](docs/method.md).

## Try it

Windows PowerShell, Python 3.11+. The first commands need no API key:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m pytest -q
python -m reviewbench graph query right_reason     # the main table, from the published data
python -m reviewbench report results\samples-v2    # rebuild a result table from the logged calls
```

**Compare models in the browser.** `ui` opens a page on your own computer: paste code, or load one of the 22 real bugs,
tick the models and read their answers side by side.

```powershell
python -m reviewbench ui
```

"Add your own model" takes any service or local server with an OpenAI-compatible API. Keys stay in `.env` on your
computer: the page asks only for the variable's name, and each key is sent only to that model's provider.

**Measure your own model.** A model added in the page works in every command. You can also add it under `reviewers:` in
`config.yaml`:

```yaml
  my-model:
    adapter: openai                     # or ollama, gemini
    url: https://api.openai.com/v1
    model: <model id>
    api_key_env: OPENAI_API_KEY         # the variable in .env; leave out for a local server
    usd_per_mtok_input: 0               # set both prices to log the cost and to make max_cost_usd work
    usd_per_mtok_output: 0
    max_cost_usd: 1.0
```

```powershell
python -m reviewbench run --reviewers my-model --prompts neutral_v1 --limit 5 --run-id my-run   # 5 calls first
python -m reviewbench run --reviewers my-model --prompts neutral_v1 --run-id my-run             # then all 200
python -m reviewbench report results\my-run
```

This gives catch rate, localization, false alarms and cost. Whether the *reason* is right still has to be judged by
hand.

**Review a git change.** `review-diff` reviews each changed function and exits 1 on a bug or if a review failed, so it
works as a pre-commit hook. The review graph, `route`, `search` and the MCP server are in
[docs/graph.md](docs/graph.md).

## Known limitations

- Injected bugs are small and synthetic, HumanEval functions are short, and both HumanEval and MBPP may be in the models' training data.
- Samples are few (92–300 per set, 22 real bugs); intervals are next to the rates in the results.
- "Correct" means "passes the tests". Some reference solutions are wrong, so some false alarms are real findings.
- Few prompts were tested, and results can depend on their wording. Not every reviewer ran every prompt.
- Reviewers do not run under identical settings (thinking level, temperature).
- Three writer models. On the first two the classes and grades are one person's judgement, on the third an AI's.

Full list: [docs/method.md](docs/method.md#known-limitations).

## Credits and license

Claude Code (Anthropic) was used as a coding assistant. The project began with a [2-minute demo video](https://youtu.be/s-okHGpPD0M)
and a [Devpost entry](https://devpost.com/software/review-bench) about the graph layer; where they claim that `route`
halves the cost, this README replaces them.

MIT, see [LICENSE](LICENSE). The personas in `prompts/personas/` come from three public MIT-licensed agent collections
(The Agency, wshobson/agents, VoltAgent; [texts and licenses](prompts/personas/LICENSES.md),
[results](docs/results.md#persona-results-role-prompts-from-popular-claude-code-agents)). HumanEval, MBPP+ and
BigCodeBench samples keep their datasets' licenses.
