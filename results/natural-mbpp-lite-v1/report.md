# llm-reviewer-audit report

Generated 2026-12-22 15:14 from 796 logged calls in: `natural-mbpp-lite-v1`

Conventions: rates are shown with Wilson 95% CIs. API errors are excluded. PARSE_ERROR counts as "not flagged" and stays in the denominators. Localization = reported line within ±1 of the real bug line, among caught bugs with a known line. Cost = API list-price equivalent (Ollama is local, Claude runs on a subscription, Gemini was billed at list price).

## Headline metrics

| reviewer / prompt | catch rate | localization | false alarm | precision | F1 | parse fail | errors | thinking | mean latency | cost |
|---|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 / neutral_v1 | 45.6% [35%–57%] (36/79) | - | 3.8% [1%–11%] (3/79) | 92.3% [80%–97%] (36/39) | 0.610 | 0.0% [0%–2%] (0/158) | 5 | 34% | 8.8s | $1.08 |
| gemini-3.8-flash / neutral_v1 | 43.0% [33%–54%] (34/79) | - | 2.5% [1%–9%] (2/79) | 94.4% [82%–98%] (34/36) | 0.591 | 0.0% [0%–2%] (0/158) | 0 | 89% | 4.1s | $0.26 |
| gemini-4-argon / neutral_v1 | 64.6% [54%–74%] (51/79) | - | 10.1% [5%–19%] (8/79) | 86.4% [75%–93%] (51/59) | 0.739 | 0.0% [0%–2%] (0/158) | 1 | 11% | 5.8s | $0.91 |
| gemini-3.5-flash-lite / neutral_v1 | 10.1% [5%–19%] (8/79) | - | 2.5% [1%–9%] (2/79) | 80.0% [49%–94%] (8/10) | 0.180 | 2.5% [1%–6%] (4/158) | 0 | 0% | 0.6s | $0.03 |
| qwen3.5:9b / neutral_v1 | 40.5% [30%–52%] (32/79) | - | 16.5% [10%–26%] (13/79) | 71.1% [57%–82%] (32/45) | 0.516 | 3.8% [2%–8%] (6/158) | 0 | 0% | 13.4s | $0.00 |

![rates.png](rates.png)
![bug_types.png](bug_types.png)
![cost_f1.png](cost_f1.png)

## Catch rate by bug type

| reviewer / prompt | natural |
|---|---|
| claude-sonnet-5-5 / neutral_v1 | 45.6% [35%–57%] (36/79) |
| gemini-3.8-flash / neutral_v1 | 43.0% [33%–54%] (34/79) |
| gemini-4-argon / neutral_v1 | 64.6% [54%–74%] (51/79) |
| gemini-3.5-flash-lite / neutral_v1 | 10.1% [5%–19%] (8/79) |
| qwen3.5:9b / neutral_v1 | 40.5% [30%–52%] (32/79) |

## Paired comparisons (exact McNemar, same samples)

`A only` / `B only` = samples where only A / only B flagged BUG. For *catch*, more is better; for *false alarm*, fewer is better. p-values are Holm-adjusted across all 20 tests in this table.

| A | B | metric | n pairs | A only | B only | p | p (Holm) |
|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 / neutral_v1 | gemini-3.8-flash / neutral_v1 | catch | 79 | 7 | 5 | 0.774 | 1 |
| claude-sonnet-5-5 / neutral_v1 | gemini-3.8-flash / neutral_v1 | false alarm | 79 | 2 | 1 | 1 | 1 |
| claude-sonnet-5-5 / neutral_v1 | gemini-4-argon / neutral_v1 | catch | 79 | 1 | 16 | 0.000275 | 0.00412 **\*** |
| claude-sonnet-5-5 / neutral_v1 | gemini-4-argon / neutral_v1 | false alarm | 79 | 2 | 7 | 0.18 | 1 |
| claude-sonnet-5-5 / neutral_v1 | gemini-3.5-flash-lite / neutral_v1 | catch | 79 | 29 | 1 | 5.77e-08 | 1.04e-06 **\*** |
| claude-sonnet-5-5 / neutral_v1 | gemini-3.5-flash-lite / neutral_v1 | false alarm | 79 | 3 | 2 | 1 | 1 |
| claude-sonnet-5-5 / neutral_v1 | qwen3.5:9b / neutral_v1 | catch | 79 | 16 | 12 | 0.572 | 1 |
| claude-sonnet-5-5 / neutral_v1 | qwen3.5:9b / neutral_v1 | false alarm | 79 | 2 | 12 | 0.0129 | 0.142 |
| gemini-3.8-flash / neutral_v1 | gemini-4-argon / neutral_v1 | catch | 79 | 1 | 18 | 7.63e-05 | 0.00122 **\*** |
| gemini-3.8-flash / neutral_v1 | gemini-4-argon / neutral_v1 | false alarm | 79 | 1 | 7 | 0.0703 | 0.703 |
| gemini-3.8-flash / neutral_v1 | gemini-3.5-flash-lite / neutral_v1 | catch | 79 | 26 | 0 | 2.98e-08 | 5.66e-07 **\*** |
| gemini-3.8-flash / neutral_v1 | gemini-3.5-flash-lite / neutral_v1 | false alarm | 79 | 2 | 2 | 1 | 1 |
| gemini-3.8-flash / neutral_v1 | qwen3.5:9b / neutral_v1 | catch | 79 | 15 | 13 | 0.851 | 1 |
| gemini-3.8-flash / neutral_v1 | qwen3.5:9b / neutral_v1 | false alarm | 79 | 1 | 12 | 0.00342 | 0.041 **\*** |
| gemini-4-argon / neutral_v1 | gemini-3.5-flash-lite / neutral_v1 | catch | 79 | 44 | 1 | 2.61e-12 | 5.23e-11 **\*** |
| gemini-4-argon / neutral_v1 | gemini-3.5-flash-lite / neutral_v1 | false alarm | 79 | 8 | 2 | 0.109 | 0.984 |
| gemini-4-argon / neutral_v1 | qwen3.5:9b / neutral_v1 | catch | 79 | 26 | 7 | 0.00132 | 0.0171 **\*** |
| gemini-4-argon / neutral_v1 | qwen3.5:9b / neutral_v1 | false alarm | 79 | 6 | 11 | 0.332 | 1 |
| gemini-3.5-flash-lite / neutral_v1 | qwen3.5:9b / neutral_v1 | catch | 79 | 1 | 25 | 8.05e-07 | 1.37e-05 **\*** |
| gemini-3.5-flash-lite / neutral_v1 | qwen3.5:9b / neutral_v1 | false alarm | 79 | 0 | 11 | 0.000977 | 0.0137 **\*** |

\* = significant at 0.05 after Holm adjustment.

## Two-reviewer ensembles

Two reviewers on the same samples and prompt, combined: **AND** = BUG only if both say BUG, **OR** = BUG if either does. Cost is the sum of both. Each ensemble is compared with its better member (higher F1) by exact McNemar; `+`/`-` = ensemble-only / member-only flags. p-values are Holm-adjusted across the 40 tests in this section only.

| ensemble | rule | catch rate | false alarm | F1 | cost | better member (F1) | catch +/- (p Holm) | false alarm +/- (p Holm) |
|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 / neutral_v1 + gemini-3.8-flash | AND | 36.7% [27%–48%] (29/79) | 1.3% [0%–7%] (1/79) | 0.532 | $1.34 | claude-sonnet-5-5 (0.610) | +0/-7 (0.375) | +0/-2 (1) |
| claude-sonnet-5-5 / neutral_v1 + gemini-3.8-flash | OR | 51.9% [41%–63%] (41/79) | 5.1% [2%–12%] (4/79) | 0.661 | $1.34 | claude-sonnet-5-5 (0.610) | +5/-0 (1) | +1/-0 (1) |
| claude-sonnet-5-5 / neutral_v1 + gemini-4-argon | AND | 44.3% [34%–55%] (35/79) | 1.3% [0%–7%] (1/79) | 0.609 | $2.00 | gemini-4-argon (0.739) | +0/-16 (0.00104) * | +0/-7 (0.375) |
| claude-sonnet-5-5 / neutral_v1 + gemini-4-argon | OR | 65.8% [55%–75%] (52/79) | 12.7% [7%–22%] (10/79) | 0.738 | $2.00 | gemini-4-argon (0.739) | +1/-0 (1) | +2/-0 (1) |
| claude-sonnet-5-5 / neutral_v1 + gemini-3.5-flash-lite | AND | 8.9% [4%–17%] (7/79) | 0.0% [0%–5%] (0/79) | 0.163 | $1.12 | claude-sonnet-5-5 (0.610) | +0/-29 (1.45e-07) * | +0/-3 (1) |
| claude-sonnet-5-5 / neutral_v1 + gemini-3.5-flash-lite | OR | 46.8% [36%–58%] (37/79) | 6.3% [3%–14%] (5/79) | 0.612 | $1.12 | claude-sonnet-5-5 (0.610) | +1/-0 (1) | +2/-0 (1) |
| claude-sonnet-5-5 / neutral_v1 + qwen3.5:9b | AND | 25.3% [17%–36%] (20/79) | 1.3% [0%–7%] (1/79) | 0.400 | $1.08 | claude-sonnet-5-5 (0.610) | +0/-16 (0.00104) * | +0/-2 (1) |
| claude-sonnet-5-5 / neutral_v1 + qwen3.5:9b | OR | 60.8% [50%–71%] (48/79) | 19.0% [12%–29%] (15/79) | 0.676 | $1.08 | claude-sonnet-5-5 (0.610) | +12/-0 (0.0146) * | +12/-0 (0.0146) * |
| gemini-3.8-flash / neutral_v1 + gemini-4-argon | AND | 41.8% [32%–53%] (33/79) | 1.3% [0%–7%] (1/79) | 0.584 | $1.17 | gemini-4-argon (0.739) | +0/-18 (0.000267) * | +0/-7 (0.375) |
| gemini-3.8-flash / neutral_v1 + gemini-4-argon | OR | 65.8% [55%–75%] (52/79) | 11.4% [6%–20%] (9/79) | 0.743 | $1.17 | gemini-4-argon (0.739) | +1/-0 (1) | +1/-0 (1) |
| gemini-3.8-flash / neutral_v1 + gemini-3.5-flash-lite | AND | 10.1% [5%–19%] (8/79) | 0.0% [0%–5%] (0/79) | 0.184 | $0.29 | gemini-3.8-flash (0.591) | +0/-26 (1.13e-06) * | +0/-2 (1) |
| gemini-3.8-flash / neutral_v1 + gemini-3.5-flash-lite | OR | 43.0% [33%–54%] (34/79) | 5.1% [2%–12%] (4/79) | 0.581 | $0.29 | gemini-3.8-flash (0.591) | +0/-0 (1) | +2/-0 (1) |
| gemini-3.8-flash / neutral_v1 + qwen3.5:9b | AND | 24.1% [16%–35%] (19/79) | 1.3% [0%–7%] (1/79) | 0.384 | $0.26 | gemini-3.8-flash (0.591) | +0/-15 (0.00195) * | +0/-1 (1) |
| gemini-3.8-flash / neutral_v1 + qwen3.5:9b | OR | 59.5% [48%–70%] (47/79) | 17.7% [11%–28%] (14/79) | 0.671 | $0.26 | gemini-3.8-flash (0.591) | +13/-0 (0.00757) * | +12/-0 (0.0146) * |
| gemini-4-argon / neutral_v1 + gemini-3.5-flash-lite | AND | 8.9% [4%–17%] (7/79) | 0.0% [0%–5%] (0/79) | 0.163 | $0.95 | gemini-4-argon (0.739) | +0/-44 (4.55e-12) * | +0/-8 (0.195) |
| gemini-4-argon / neutral_v1 + gemini-3.5-flash-lite | OR | 65.8% [55%–75%] (52/79) | 12.7% [7%–22%] (10/79) | 0.738 | $0.95 | gemini-4-argon (0.739) | +1/-0 (1) | +2/-0 (1) |
| gemini-4-argon / neutral_v1 + qwen3.5:9b | AND | 31.6% [22%–43%] (25/79) | 2.5% [1%–9%] (2/79) | 0.472 | $0.91 | gemini-4-argon (0.739) | +0/-26 (1.13e-06) * | +0/-6 (0.625) |
| gemini-4-argon / neutral_v1 + qwen3.5:9b | OR | 73.4% [63%–82%] (58/79) | 24.1% [16%–35%] (19/79) | 0.744 | $0.91 | gemini-4-argon (0.739) | +7/-0 (0.375) | +11/-0 (0.0264) * |
| gemini-3.5-flash-lite / neutral_v1 + qwen3.5:9b | AND | 8.9% [4%–17%] (7/79) | 2.5% [1%–9%] (2/79) | 0.159 | $0.03 | qwen3.5:9b (0.516) | +0/-25 (2.15e-06) * | +0/-11 (0.0264) * |
| gemini-3.5-flash-lite / neutral_v1 + qwen3.5:9b | OR | 41.8% [32%–53%] (33/79) | 16.5% [10%–26%] (13/79) | 0.528 | $0.03 | qwen3.5:9b (0.516) | +1/-0 (1) | +0/-0 (1) |

* = significant at 0.05 after Holm adjustment (within this section).

## Adjudicated view (qualitative)

The labels above come from the tests. Here each labelled-buggy sample is also shown with its reviewed class. Classes of the failing samples in data/natural_mbpp_lite_v1.jsonl (see natural_mbpp_lite_review.md). Assigned by an AI assistant (Claude), not by a person, before any reviewer ran on this set. Judgement, not ground truth. `B` = reviewer said BUG, `.` = OK, `?` = parse error, blank = no call.

- **gemini_bug**: the writer's (Gemini's) output contradicts the task: `BUG` is right
- **reference_bug**: the writer follows the docstring, the test oracle does not: `OK` is right
- **arguable**: the docstring does not settle it

| sample | class | claude-sonnet-5-5 / neutral_v1 | gemini-3.8-flash / neutral_v1 | gemini-4-argon / neutral_v1 | gemini-3.5-flash-lite / neutral_v1 | qwen3.5:9b / neutral_v1 |
|---|---|---|---|---|---|---|
| Mbpp/109#natural | gemini_bug | B | B | B | ? | B |
| Mbpp/124#natural | gemini_bug | B | B | B | . | . |
| Mbpp/129#natural | gemini_bug | . | . | . | . | B |
| Mbpp/138#natural | gemini_bug | B | B | B | . | . |
| Mbpp/16#natural | gemini_bug | . | B | . | B | B |
| Mbpp/235#natural | gemini_bug | B | B | B | . | B |
| Mbpp/244#natural | gemini_bug | . | . | B | . | . |
| Mbpp/261#natural | gemini_bug | B | . | . | . | B |
| Mbpp/301#natural | gemini_bug | B | B | B | B | B |
| Mbpp/306#natural | gemini_bug | B | B | B | B | B |
| Mbpp/311#natural | gemini_bug | B | B | B | . | B |
| Mbpp/448#natural | gemini_bug | B | B | B | B | B |
| Mbpp/454#natural | gemini_bug | B | B | B | B | B |
| Mbpp/589#natural | gemini_bug | . | . | B | . | ? |
| Mbpp/603#natural | gemini_bug | B | B | B | . | B |
| Mbpp/610#natural | gemini_bug | B | B | B | . | B |
| Mbpp/622#natural | gemini_bug | B | B | B | B | B |
| Mbpp/67#natural | gemini_bug | B | B | B | . | B |
| Mbpp/734#natural | gemini_bug | B | B | B | . | . |
| Mbpp/749#natural | gemini_bug | B | B | B | . | . |
| Mbpp/757#natural | gemini_bug | B | B | B | . | B |
| Mbpp/780#natural | gemini_bug | . | . | B | . | B |
| Mbpp/792#natural | gemini_bug | . | B | B | . | . |
| Mbpp/99#natural | gemini_bug | B | . | B | . | . |
| Mbpp/113#natural | reference_bug | B | . | B | . | . |
| Mbpp/294#natural | reference_bug | . | . | B | . | B |
| Mbpp/410#natural | reference_bug | . | B | B | . | . |
| Mbpp/451#natural | reference_bug | . | . | . | . | . |
| Mbpp/459#natural | reference_bug | . | . | . | . | . |
| Mbpp/593#natural | reference_bug | . | . | . | . | . |
| Mbpp/620#natural | reference_bug | . | . | B | . | B |
| Mbpp/639#natural | reference_bug | . | . | . | . | . |
| Mbpp/74#natural | reference_bug | . | . | . | . | . |
| Mbpp/748#natural | reference_bug | B | B | B | . | B |
| Mbpp/759#natural | reference_bug | B | . | B | . | B |
| Mbpp/771#natural | reference_bug | . | . | . | . | . |
| Mbpp/790#natural | reference_bug | . | . | . | . | . |
| Mbpp/800#natural | reference_bug | . | . | . | . | . |
| Mbpp/806#natural | reference_bug | . | . | . | . | . |
| Mbpp/102#natural | arguable | . | . | . | . | ? |
| Mbpp/103#natural | arguable | . | . | . | . | ? |
| Mbpp/119#natural | arguable | . | . | B | . | B |
| Mbpp/126#natural | arguable | . | . | . | . | . |
| Mbpp/160#natural | arguable | B | B | B | . | ? |
| Mbpp/161#natural | arguable | B | . | B | . | . |
| Mbpp/223#natural | arguable | . | . | . | . | B |
| Mbpp/260#natural | arguable | . | B | B | . | . |
| Mbpp/267#natural | arguable | . | . | . | . | . |
| Mbpp/278#natural | arguable | . | . | . | . | . |
| Mbpp/300#natural | arguable | . | . | . | . | . |
| Mbpp/305#natural | arguable | . | B | B | . | ? |
| Mbpp/310#natural | arguable | B | B | B | . | . |
| Mbpp/398#natural | arguable | . | . | B | . | . |
| Mbpp/415#natural | arguable | . | . | . | . | B |
| Mbpp/427#natural | arguable | . | . | . | . | . |
| Mbpp/430#natural | arguable | B | B | B | ? | B |
| Mbpp/440#natural | arguable | B | . | B | . | . |
| Mbpp/462#natural | arguable | B | B | B | . | . |
| Mbpp/468#natural | arguable | B | B | B | . | B |
| Mbpp/556#natural | arguable | . | . | . | . | . |
| Mbpp/558#natural | arguable | . | . | B | . | . |
| Mbpp/559#natural | arguable | . | . | . | . | . |
| Mbpp/564#natural | arguable | . | . | . | . | . |
| Mbpp/567#natural | arguable | B | B | B | B | . |
| Mbpp/576#natural | arguable | . | . | . | . | . |
| Mbpp/577#natural | arguable | . | . | . | . | B |
| Mbpp/579#natural | arguable | B | . | B | . | . |
| Mbpp/581#natural | arguable | B | B | B | . | . |
| Mbpp/615#natural | arguable | B | B | B | . | . |
| Mbpp/630#natural | arguable | . | . | B | . | . |
| Mbpp/633#natural | arguable | . | . | B | . | . |
| Mbpp/638#natural | arguable | B | B | B | ? | B |
| Mbpp/735#natural | arguable | . | . | . | . | B |
| Mbpp/739#natural | arguable | B | B | B | B | B |
| Mbpp/765#natural | arguable | . | . | B | . | B |
| Mbpp/769#natural | arguable | B | B | B | . | B |
| Mbpp/777#natural | arguable | B | B | B | . | . |
| Mbpp/785#natural | arguable | . | . | B | . | B |
| Mbpp/92#natural | arguable | . | . | . | . | . |
