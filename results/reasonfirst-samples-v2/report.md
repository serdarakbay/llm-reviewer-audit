# llm-reviewer-audit report

Generated 2026-12-23 14:41 from 134 logged calls in: `reasonfirst-samples-v2`

Conventions: rates are shown with Wilson 95% CIs. API errors are excluded. PARSE_ERROR counts as "not flagged" and stays in the denominators. Localization = reported line within ±1 of the real bug line, among caught bugs with a known line. Cost = API list-price equivalent (Ollama is local, Claude runs on a subscription, Gemini was billed at list price).

## Headline metrics

| reviewer / prompt | catch rate | localization | false alarm | precision | F1 | parse fail | errors | thinking | mean latency | cost |
|---|---|---|---|---|---|---|---|---|---|---|
| qwen3.5:9b / reasonfirst_v1 | 92.5% [84%–97%] (62/67) | 79.0% [67%–87%] (49/62) | 52.2% [40%–64%] (35/67) | 63.9% [54%–73%] (62/97) | 0.756 | 0.0% [0%–3%] (0/134) | 0 | 0% | 10.0s | $0.00 |

![rates.png](rates.png)
![bug_types.png](bug_types.png)
![cost_f1.png](cost_f1.png)

## Catch rate by bug type

| reviewer / prompt | arith_op | bool_op | comparison_flip | off_by_one | remove_branch | wrong_return |
|---|---|---|---|---|---|---|
| qwen3.5:9b / reasonfirst_v1 | 100.0% [70%–100%] (9/9) | 100.0% [34%–100%] (2/2) | 78.6% [52%–92%] (11/14) | 100.0% [85%–100%] (22/22) | 90.0% [60%–98%] (9/10) | 90.0% [60%–98%] (9/10) |

## Paired comparisons (exact McNemar, same samples)

`A only` / `B only` = samples where only A / only B flagged BUG. For *catch*, more is better; for *false alarm*, fewer is better. p-values are Holm-adjusted across all 0 tests in this table.

| A | B | metric | n pairs | A only | B only | p | p (Holm) |
|---|---|---|---|---|---|---|---|

\* = significant at 0.05 after Holm adjustment.

## Two-reviewer ensembles

Two reviewers on the same samples and prompt, combined: **AND** = BUG only if both say BUG, **OR** = BUG if either does. Cost is the sum of both. Each ensemble is compared with its better member (higher F1) by exact McNemar; `+`/`-` = ensemble-only / member-only flags. p-values are Holm-adjusted across the 0 tests in this section only.

| ensemble | rule | catch rate | false alarm | F1 | cost | better member (F1) | catch +/- (p Holm) | false alarm +/- (p Holm) |
|---|---|---|---|---|---|---|---|---|

* = significant at 0.05 after Holm adjustment (within this section).
