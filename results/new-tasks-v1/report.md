# llm-reviewer-audit report

Generated 2026-12-23 17:46 from 560 logged calls in: `new-tasks-v1`

Conventions: rates are shown with Wilson 95% CIs. API errors are excluded. PARSE_ERROR counts as "not flagged" and stays in the denominators. Localization = reported line within ±1 of the real bug line, among caught bugs with a known line. Cost = API list-price equivalent (Ollama is local, Claude runs on a subscription, Gemini was billed at list price).

## Headline metrics

| reviewer / prompt | catch rate | localization | false alarm | precision | F1 | parse fail | errors | thinking | mean latency | cost |
|---|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 / neutral_v1 | 98.2% [91%–100%] (55/56) | - | 33.9% [23%–47%] (19/56) | 74.3% [63%–83%] (55/74) | 0.846 | 0.0% [0%–3%] (0/112) | 0 | 61% | 6.9s | $1.28 |
| gemini-3.8-flash / neutral_v1 | 100.0% [94%–100%] (56/56) | - | 28.6% [18%–41%] (16/56) | 77.8% [67%–86%] (56/72) | 0.875 | 0.0% [0%–3%] (0/112) | 0 | 89% | 5.1s | $0.28 |
| gemini-4-argon / neutral_v1 | 100.0% [94%–100%] (56/56) | - | 62.5% [49%–74%] (35/56) | 61.5% [51%–71%] (56/91) | 0.762 | 0.0% [0%–3%] (0/112) | 0 | 10% | 3.5s | $0.67 |
| gemini-3.5-flash-lite / neutral_v1 | 85.7% [74%–93%] (48/56) | - | 32.1% [21%–45%] (18/56) | 72.7% [61%–82%] (48/66) | 0.787 | 0.0% [0%–3%] (0/112) | 0 | 0% | 0.7s | $0.05 |
| qwen3.5:9b / neutral_v1 | 87.5% [76%–94%] (49/56) | - | 55.4% [42%–68%] (31/56) | 61.3% [50%–71%] (49/80) | 0.721 | 3.6% [1%–9%] (4/112) | 0 | 0% | 13.3s | $0.00 |

![rates.png](rates.png)
![bug_types.png](bug_types.png)
![cost_f1.png](cost_f1.png)

## Catch rate by bug type

| reviewer / prompt | natural |
|---|---|
| claude-sonnet-5-5 / neutral_v1 | 98.2% [91%–100%] (55/56) |
| gemini-3.8-flash / neutral_v1 | 100.0% [94%–100%] (56/56) |
| gemini-4-argon / neutral_v1 | 100.0% [94%–100%] (56/56) |
| gemini-3.5-flash-lite / neutral_v1 | 85.7% [74%–93%] (48/56) |
| qwen3.5:9b / neutral_v1 | 87.5% [76%–94%] (49/56) |

## Paired comparisons (exact McNemar, same samples)

`A only` / `B only` = samples where only A / only B flagged BUG. For *catch*, more is better; for *false alarm*, fewer is better. p-values are Holm-adjusted across all 20 tests in this table.

| A | B | metric | n pairs | A only | B only | p | p (Holm) |
|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 / neutral_v1 | gemini-3.8-flash / neutral_v1 | catch | 56 | 0 | 1 | 1 | 1 |
| claude-sonnet-5-5 / neutral_v1 | gemini-3.8-flash / neutral_v1 | false alarm | 56 | 7 | 4 | 0.549 | 1 |
| claude-sonnet-5-5 / neutral_v1 | gemini-4-argon / neutral_v1 | catch | 56 | 0 | 1 | 1 | 1 |
| claude-sonnet-5-5 / neutral_v1 | gemini-4-argon / neutral_v1 | false alarm | 56 | 0 | 16 | 3.05e-05 | 0.00058 **\*** |
| claude-sonnet-5-5 / neutral_v1 | gemini-3.5-flash-lite / neutral_v1 | catch | 56 | 8 | 1 | 0.0391 | 0.352 |
| claude-sonnet-5-5 / neutral_v1 | gemini-3.5-flash-lite / neutral_v1 | false alarm | 56 | 9 | 8 | 1 | 1 |
| claude-sonnet-5-5 / neutral_v1 | qwen3.5:9b / neutral_v1 | catch | 56 | 6 | 0 | 0.0312 | 0.312 |
| claude-sonnet-5-5 / neutral_v1 | qwen3.5:9b / neutral_v1 | false alarm | 56 | 2 | 14 | 0.00418 | 0.0669 |
| gemini-3.8-flash / neutral_v1 | gemini-4-argon / neutral_v1 | catch | 56 | 0 | 0 | 1 | 1 |
| gemini-3.8-flash / neutral_v1 | gemini-4-argon / neutral_v1 | false alarm | 56 | 0 | 19 | 3.81e-06 | 7.63e-05 **\*** |
| gemini-3.8-flash / neutral_v1 | gemini-3.5-flash-lite / neutral_v1 | catch | 56 | 8 | 0 | 0.00781 | 0.117 |
| gemini-3.8-flash / neutral_v1 | gemini-3.5-flash-lite / neutral_v1 | false alarm | 56 | 6 | 8 | 0.791 | 1 |
| gemini-3.8-flash / neutral_v1 | qwen3.5:9b / neutral_v1 | catch | 56 | 7 | 0 | 0.0156 | 0.188 |
| gemini-3.8-flash / neutral_v1 | qwen3.5:9b / neutral_v1 | false alarm | 56 | 4 | 19 | 0.0026 | 0.0442 **\*** |
| gemini-4-argon / neutral_v1 | gemini-3.5-flash-lite / neutral_v1 | catch | 56 | 8 | 0 | 0.00781 | 0.117 |
| gemini-4-argon / neutral_v1 | gemini-3.5-flash-lite / neutral_v1 | false alarm | 56 | 18 | 1 | 7.63e-05 | 0.00137 **\*** |
| gemini-4-argon / neutral_v1 | qwen3.5:9b / neutral_v1 | catch | 56 | 7 | 0 | 0.0156 | 0.188 |
| gemini-4-argon / neutral_v1 | qwen3.5:9b / neutral_v1 | false alarm | 56 | 12 | 8 | 0.503 | 1 |
| gemini-3.5-flash-lite / neutral_v1 | qwen3.5:9b / neutral_v1 | catch | 56 | 5 | 6 | 1 | 1 |
| gemini-3.5-flash-lite / neutral_v1 | qwen3.5:9b / neutral_v1 | false alarm | 56 | 5 | 18 | 0.0106 | 0.138 |

\* = significant at 0.05 after Holm adjustment.

## Two-reviewer ensembles

Two reviewers on the same samples and prompt, combined: **AND** = BUG only if both say BUG, **OR** = BUG if either does. Cost is the sum of both. Each ensemble is compared with its better member (higher F1) by exact McNemar; `+`/`-` = ensemble-only / member-only flags. p-values are Holm-adjusted across the 40 tests in this section only.

| ensemble | rule | catch rate | false alarm | F1 | cost | better member (F1) | catch +/- (p Holm) | false alarm +/- (p Holm) |
|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 / neutral_v1 + gemini-3.8-flash | AND | 98.2% [91%–100%] (55/56) | 21.4% [13%–34%] (12/56) | 0.894 | $1.56 | gemini-3.8-flash (0.875) | +0/-1 (1) | +0/-4 (1) |
| claude-sonnet-5-5 / neutral_v1 + gemini-3.8-flash | OR | 100.0% [94%–100%] (56/56) | 41.1% [29%–54%] (23/56) | 0.830 | $1.56 | gemini-3.8-flash (0.875) | +0/-0 (1) | +7/-0 (0.406) |
| claude-sonnet-5-5 / neutral_v1 + gemini-4-argon | AND | 98.2% [91%–100%] (55/56) | 33.9% [23%–47%] (19/56) | 0.846 | $1.95 | claude-sonnet-5-5 (0.846) | +0/-0 (1) | +0/-0 (1) |
| claude-sonnet-5-5 / neutral_v1 + gemini-4-argon | OR | 100.0% [94%–100%] (56/56) | 62.5% [49%–74%] (35/56) | 0.762 | $1.95 | claude-sonnet-5-5 (0.846) | +1/-0 (1) | +16/-0 (0.0011) * |
| claude-sonnet-5-5 / neutral_v1 + gemini-3.5-flash-lite | AND | 83.9% [72%–91%] (47/56) | 17.9% [10%–30%] (10/56) | 0.832 | $1.33 | claude-sonnet-5-5 (0.846) | +0/-8 (0.25) | +0/-9 (0.129) |
| claude-sonnet-5-5 / neutral_v1 + gemini-3.5-flash-lite | OR | 100.0% [94%–100%] (56/56) | 48.2% [36%–61%] (27/56) | 0.806 | $1.33 | claude-sonnet-5-5 (0.846) | +1/-0 (1) | +8/-0 (0.25) |
| claude-sonnet-5-5 / neutral_v1 + qwen3.5:9b | AND | 87.5% [76%–94%] (49/56) | 30.4% [20%–43%] (17/56) | 0.803 | $1.28 | claude-sonnet-5-5 (0.846) | +0/-6 (0.719) | +0/-2 (1) |
| claude-sonnet-5-5 / neutral_v1 + qwen3.5:9b | OR | 98.2% [91%–100%] (55/56) | 58.9% [46%–71%] (33/56) | 0.764 | $1.28 | claude-sonnet-5-5 (0.846) | +0/-0 (1) | +14/-0 (0.00427) * |
| gemini-3.8-flash / neutral_v1 + gemini-4-argon | AND | 100.0% [94%–100%] (56/56) | 28.6% [18%–41%] (16/56) | 0.875 | $0.95 | gemini-3.8-flash (0.875) | +0/-0 (1) | +0/-0 (1) |
| gemini-3.8-flash / neutral_v1 + gemini-4-argon | OR | 100.0% [94%–100%] (56/56) | 62.5% [49%–74%] (35/56) | 0.762 | $0.95 | gemini-3.8-flash (0.875) | +0/-0 (1) | +19/-0 (0.000153) * |
| gemini-3.8-flash / neutral_v1 + gemini-3.5-flash-lite | AND | 85.7% [74%–93%] (48/56) | 17.9% [10%–30%] (10/56) | 0.842 | $0.33 | gemini-3.8-flash (0.875) | +0/-8 (0.25) | +0/-6 (0.719) |
| gemini-3.8-flash / neutral_v1 + gemini-3.5-flash-lite | OR | 100.0% [94%–100%] (56/56) | 42.9% [31%–56%] (24/56) | 0.824 | $0.33 | gemini-3.8-flash (0.875) | +0/-0 (1) | +8/-0 (0.25) |
| gemini-3.8-flash / neutral_v1 + qwen3.5:9b | AND | 87.5% [76%–94%] (49/56) | 21.4% [13%–34%] (12/56) | 0.838 | $0.28 | gemini-3.8-flash (0.875) | +0/-7 (0.406) | +0/-4 (1) |
| gemini-3.8-flash / neutral_v1 + qwen3.5:9b | OR | 100.0% [94%–100%] (56/56) | 62.5% [49%–74%] (35/56) | 0.762 | $0.28 | gemini-3.8-flash (0.875) | +0/-0 (1) | +19/-0 (0.000153) * |
| gemini-4-argon / neutral_v1 + gemini-3.5-flash-lite | AND | 85.7% [74%–93%] (48/56) | 30.4% [20%–43%] (17/56) | 0.793 | $0.72 | gemini-3.5-flash-lite (0.787) | +0/-0 (1) | +0/-1 (1) |
| gemini-4-argon / neutral_v1 + gemini-3.5-flash-lite | OR | 100.0% [94%–100%] (56/56) | 64.3% [51%–76%] (36/56) | 0.757 | $0.72 | gemini-3.5-flash-lite (0.787) | +8/-0 (0.25) | +18/-0 (0.00029) * |
| gemini-4-argon / neutral_v1 + qwen3.5:9b | AND | 87.5% [76%–94%] (49/56) | 41.1% [29%–54%] (23/56) | 0.766 | $0.67 | gemini-4-argon (0.762) | +0/-7 (0.406) | +0/-12 (0.0166) * |
| gemini-4-argon / neutral_v1 + qwen3.5:9b | OR | 100.0% [94%–100%] (56/56) | 76.8% [64%–86%] (43/56) | 0.723 | $0.67 | gemini-4-argon (0.762) | +0/-0 (1) | +8/-0 (0.25) |
| gemini-3.5-flash-lite / neutral_v1 + qwen3.5:9b | AND | 76.8% [64%–86%] (43/56) | 23.2% [14%–36%] (13/56) | 0.768 | $0.05 | gemini-3.5-flash-lite (0.787) | +0/-5 (1) | +0/-5 (1) |
| gemini-3.5-flash-lite / neutral_v1 + qwen3.5:9b | OR | 96.4% [88%–99%] (54/56) | 64.3% [51%–76%] (36/56) | 0.740 | $0.05 | gemini-3.5-flash-lite (0.787) | +6/-0 (0.719) | +18/-0 (0.00029) * |

* = significant at 0.05 after Holm adjustment (within this section).
