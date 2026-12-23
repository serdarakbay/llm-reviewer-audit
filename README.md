# llm-reviewer-audit

[![tests](https://github.com/serdarakbay/llm-reviewer-audit/actions/workflows/tests.yml/badge.svg)](https://github.com/serdarakbay/llm-reviewer-audit/actions/workflows/tests.yml)

**When an LLM reviewer says "BUG", does it know what the bug is?** This project measures it, and gives you a tool to test
reviewers on your own Python project.

![try-repo puts 12 bugs into toolz; three reviewers each find 11, for the right reason 11, 11 and 8 times](docs/img/try_repo.svg)

By catches alone the three reviewers look the same. The reasons and the false alarms tell them apart.
[Results page](https://serdarakbay.github.io/llm-reviewer-audit/) · [full report of this run](docs/example_try_repo.md)

## Main finding: from weaker reviewers, a right verdict is often a lucky one

Five reviewers read 22 pieces of model-written code, each with a real bug. Every `BUG` answer was graded: does it name the actual
defect?

| reviewer (neutral prompt) | said `BUG` | right reason | partly right | wrong reason |
|---|---|---|---|---|
| Claude Sonnet 5.5 | 10 of 22 | **9** | 0 | 1 |
| Gemini 4 Argon | 8 of 22 | **7** | 1 | 0 |
| Gemini 3.8 Flash | 9 of 22 | **7** | 1 | 1 |
| Qwen 3.5 9B (local) | 15 of 22 | **4** | 2 | 9 |
| Gemini 3.5 Flash-Lite | 12 of 22 | **3** | 2 | 7 |

- By verdict alone, the local Qwen looks like the best bug finder. By reason it is near the bottom.
- Claude, Flash and Argon gave the right reason in **23 of 27** `BUG` verdicts, Flash-Lite and Qwen in **7 of 27**.
- On [24 more bugs](docs/results.md#a-weaker-writer-gemini-flash-lite-natural_mbpp_lite_v1) from a weaker writer the pattern is the same: 56 of 57 against 5 of 22.
- On [17 hard-to-see bugs from new tasks](docs/new_tasks_plan.md#results), with all rules fixed before the run, it is 46 of 50 against
  10 of 29. Qwen said `BUG` on 14 of these bugs and knew the reason for 2.

**Example:** for "count the odd values when rotating a binary string n times", the code reads `s[(i + 1) % length]` instead of
`s[i % length]`. All five say `BUG` and point at the right line. Qwen explains that the *first* character should be checked: it caught
the bug without understanding it.

**How far to trust this:** 22 bugs is a small number, and all reviewers judged the same ones. An AI (Claude) confirmed the bugs and
graded the answers, and Claude is also the reviewer with the most right reasons. Gemini Argon then
[graded the same answers blind](docs/second_grading.md), under rules fixed before the run: 25 of 27 against 8 of 27. No person has checked the
grades yet. The strong / weak grouping was made after seeing the results. [Every grade](docs/right_reason_review.md) is published.

## Try reviewers on your own project

```
pip install git+https://github.com/serdarakbay/llm-reviewer-audit
reviewbench try-repo path/to/project --bugs 20                                         # makes the bugs: no model, no key
reviewbench try-repo path/to/project --reviewers gemini,claude --judge gemini-argon    # reviews them, asks before it costs
```

It copies your project, changes one spot in one function at a time, and keeps the change if your tests catch it. Each reviewer sees
the original and the buggy function. A judge model, which knows the change, grades the reasons. Your files are never changed.
[How it works, models, keys and limits](docs/try_repo.md).

## Decisions, and why

| Decision | Why |
|---|---|
| Grade the reason, not only the verdict | By verdict Qwen 9B looks like the best bug finder (15 of 22). By reason it finds 4. |
| Check every failing solution before calling it a bug | Only 20 of 106 failing MBPP+ solutions had a real bug. Test labels alone would have measured the tests. |
| Change one spot in the original source text | The buggy and the correct version differ on one line, so a reviewer cannot tell them apart by style. |
| Compare reviewers on the same samples, with adjusted p-values | Small sets make lucky differences likely. Several gaps that looked real did not survive. |
| Add a second grader from another model family | The first grader, Claude, is also a reviewer. All its own answers kept their grade. |
| Withdraw the `route` claim | A fairer baseline showed that always using one good reviewer is as good and as cheap. |

**For daily use** the results suggest a strong model for its reasons. A 9B local model costs nothing, but its `BUG` needs a second look. False
alarms do not carry over: Gemini 4 Argon had the fewest on two sets (18% and 19%) and the most on the newest one (35 of 56 passing
solutions). So [measure on your own code](#try-reviewers-on-your-own-project).

## What did not work

- **Picking a reviewer per file.** A graph-based router looked half as expensive at first. Against always using one good reviewer it was
  neither better nor cheaper, so [the claim is withdrawn](docs/graph.md#route-which-reviewer-for-this-code).
- **Prompt tricks.** An adversarial prompt, an "edge cases first" prompt and 7 personas gave no clear improvement. Asking Qwen for the
  reason before the verdict changed nothing: 7 of 44 bugs either way.
- **A larger open model as a replacement.** Qwen 3.8 27B names 11 of 44 real bugs, the 9B model 7, Claude and Argon 27 and 28.
- **Finding a same-model effect.** Claude and Flash were not visibly worse or better on their own code; 10 bugs per writer cannot rule it out.

## Injected bugs: the larger sets

1,279 code samples and 18,981 logged calls in total. FA = false alarm: correct code flagged as buggy. Neutral prompt.

| reviewer | HumanEval (`samples_v1`) | MBPP+ (`samples_v2`) | BigCodeBench (`samples_v3`) | USD per call (v2 · v3) |
|---|---|---|---|---|
| Claude Sonnet 5.5 | F1 0.952 · FA 10% | F1 0.841 · FA 25% | F1 0.876 · FA 27% | 0.0072 · 0.0109 (list price) |
| Gemini 4 Argon | F1 0.952 · FA 10% | F1 0.887 · FA 18% | F1 0.911 · FA 19% | 0.0013 (half of today's price) · 0.0055 |
| Gemini 3.8 Flash | F1 0.939 · FA 13% | F1 0.840 · FA 30% | F1 0.812 · FA 45% | 0.0019 · 0.0022 |
| Gemini 3.5 Flash-Lite | F1 0.857 · FA 28% | F1 0.764 · FA 45% | F1 0.776 · FA 55% | 0.0003 · 0.0005 |
| Qwen 3.5 9B (local) | F1 0.816 · FA 35% | F1 0.744 · FA 61% | F1 0.700 · FA 79% | 0 · 0 |

Strong reviewers catch 91–100% of the injected bugs on every set. False alarms separate them, and some of those are real defects in the
reference solutions. Intervals, significance tests and all tables: [docs/results.md](docs/results.md).

## Related work

That a correct verdict can rest on a wrong reason is known; this is a small check of it on model-written Python, with every answer
published. [SecLLMHolmes](https://arxiv.org/abs/2312.12575) (2023) found unfaithful reasoning about security bugs, [DREA](https://arxiv.org/abs/2607.13439) (2026) a
flawed rationale behind 26–55% of correct vulnerability reports, and [RTLReviewBench](https://arxiv.org/abs/2611.21678) (2026) correct verdicts on Verilog that rest
on false claims. [Are LLMs Reliable Code Reviewers?](https://arxiv.org/abs/2603.00539) (2026) shows that LLMs often reject correct code.
[ReviewReplay](https://github.com/GgauravJ05/reviewreplay) tests reviewers on the past bugs of your own repository.

## Known limitations

- Few real bugs, judged by AIs. Injected bugs are small and synthetic, and HumanEval and MBPP may be in the models' training data.
- "Correct" means "passes the tests"; some reference solutions are wrong.
- Results can depend on the prompt, and thinking level and temperature are not identical across reviewers.

Method, all limits and how to reproduce every number: [docs/method.md](docs/method.md).

## Credits and license

Claude Code (Anthropic) was used as a coding assistant. The project was called review-bench until December
2026; the Python package is still `reviewbench`. It began with a [2-minute demo video](https://youtu.be/s-okHGpPD0M)
and a [Devpost entry](https://devpost.com/software/review-bench) about the graph layer; where they claim that `route`
halves the cost, or that the bugs were judged by hand (an AI assistant did it), this README replaces them.

MIT, see [LICENSE](LICENSE). The personas in `prompts/personas/` come from three public MIT-licensed agent collections
(The Agency, wshobson/agents, VoltAgent; [texts and licenses](prompts/personas/LICENSES.md),
[results](docs/results.md#persona-results-role-prompts-from-popular-claude-code-agents)). HumanEval, MBPP+ and
BigCodeBench samples keep their datasets' licenses.
