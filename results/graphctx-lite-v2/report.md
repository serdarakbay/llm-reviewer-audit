# llm-reviewer-audit report

Generated 2026-12-07 18:03 from 268 logged calls in: `graphctx-lite-v2`

Conventions: rates are shown with Wilson 95% CIs. API errors are excluded. PARSE_ERROR counts as "not flagged" and stays in the denominators. Localization = reported line within ±1 of the real bug line, among caught bugs with a known line. Cost = API list-price equivalent (Ollama is local, Claude runs on a subscription, Gemini was billed at list price).

## Headline metrics

| reviewer / prompt | catch rate | localization | false alarm | precision | F1 | parse fail | errors | thinking | mean latency | cost |
|---|---|---|---|---|---|---|---|---|---|---|
| gemini-3.5-flash-lite / graphctx_v1 | 85.1% [75%–92%] (57/67) | 89.5% [79%–95%] (51/57) | 31.3% [22%–43%] (21/67) | 73.1% [62%–82%] (57/78) | 0.786 | 0.7% [0%–4%] (1/134) | 0 | 0% | 0.7s | $0.04 |
| gemini-3.5-flash-lite / neutral_v1 | 92.5% [84%–97%] (62/67) | 87.1% [77%–93%] (54/62) | 43.3% [32%–55%] (29/67) | 68.1% [58%–77%] (62/91) | 0.785 | 0.7% [0%–4%] (1/134) | 0 | 0% | 0.7s | $0.03 |

![rates.png](rates.png)
![bug_types.png](bug_types.png)
![cost_f1.png](cost_f1.png)

## Catch rate by bug type

| reviewer / prompt | arith_op | bool_op | comparison_flip | off_by_one | remove_branch | wrong_return |
|---|---|---|---|---|---|---|
| gemini-3.5-flash-lite / graphctx_v1 | 100.0% [70%–100%] (9/9) | 100.0% [34%–100%] (2/2) | 78.6% [52%–92%] (11/14) | 95.5% [78%–99%] (21/22) | 60.0% [31%–83%] (6/10) | 80.0% [49%–94%] (8/10) |
| gemini-3.5-flash-lite / neutral_v1 | 100.0% [70%–100%] (9/9) | 100.0% [34%–100%] (2/2) | 78.6% [52%–92%] (11/14) | 100.0% [85%–100%] (22/22) | 80.0% [49%–94%] (8/10) | 100.0% [72%–100%] (10/10) |

## Paired comparisons (exact McNemar, same samples)

`A only` / `B only` = samples where only A / only B flagged BUG. For *catch*, more is better; for *false alarm*, fewer is better. p-values are Holm-adjusted across all 2 tests in this table.

| A | B | metric | n pairs | A only | B only | p | p (Holm) |
|---|---|---|---|---|---|---|---|
| gemini-3.5-flash-lite / graphctx_v1 | gemini-3.5-flash-lite / neutral_v1 | catch | 67 | 1 | 6 | 0.125 | 0.125 |
| gemini-3.5-flash-lite / graphctx_v1 | gemini-3.5-flash-lite / neutral_v1 | false alarm | 67 | 1 | 9 | 0.0215 | 0.043 **\*** |

\* = significant at 0.05 after Holm adjustment.

## Two-reviewer ensembles

Two reviewers on the same samples and prompt, combined: **AND** = BUG only if both say BUG, **OR** = BUG if either does. Cost is the sum of both. Each ensemble is compared with its better member (higher F1) by exact McNemar; `+`/`-` = ensemble-only / member-only flags. p-values are Holm-adjusted across the 0 tests in this section only.

| ensemble | rule | catch rate | false alarm | F1 | cost | better member (F1) | catch +/- (p Holm) | false alarm +/- (p Holm) |
|---|---|---|---|---|---|---|---|---|

* = significant at 0.05 after Holm adjustment (within this section).

## Adjudicated view (qualitative)

The labels above come from the tests. Here each labelled-buggy sample is also shown with its reviewed class. Adjudication by an AI assistant (Claude), not a person, of the 67 subtle mutants in data/samples_v2.jsonl (see samples_v2_review.md). Judgement, not ground truth; used only for the separate 'adjudicated view' in reports. `B` = reviewer said BUG, `.` = OK, `?` = parse error, blank = no call.

- **arguable**: the docstring does not settle it
- **visible_bug**: the mutant breaks behaviour the task sentence or its example fixes: `BUG` is right
- **out_of_spec**: the mutant differs only on inputs the task does not admit or define: `OK` is defensible

| sample | class | gemini-3.5-flash-lite / graphctx_v1 | gemini-3.5-flash-lite / neutral_v1 |
|---|---|---|---|
| Mbpp/137#remove_branch | arguable | . | B |
| Mbpp/245#comparison_flip | arguable | B | . |
| Mbpp/311#remove_branch | arguable | . | B |
| Mbpp/607#remove_branch | arguable | B | B |
| Mbpp/639#off_by_one | arguable | B | B |
| Mbpp/771#bool_op | arguable | B | B |
| Mbpp/100#arith_op | visible_bug | B | B |
| Mbpp/109#off_by_one | visible_bug | B | B |
| Mbpp/113#remove_branch | visible_bug | B | B |
| Mbpp/128#comparison_flip | visible_bug | B | B |
| Mbpp/129#remove_branch | visible_bug | B | B |
| Mbpp/138#comparison_flip | visible_bug | B | B |
| Mbpp/160#arith_op | visible_bug | B | B |
| Mbpp/162#wrong_return | visible_bug | . | B |
| Mbpp/166#wrong_return | visible_bug | B | B |
| Mbpp/167#arith_op | visible_bug | B | B |
| Mbpp/20#wrong_return | visible_bug | B | B |
| Mbpp/222#off_by_one | visible_bug | B | B |
| Mbpp/223#wrong_return | visible_bug | B | B |
| Mbpp/239#off_by_one | visible_bug | B | B |
| Mbpp/244#wrong_return | visible_bug | . | B |
| Mbpp/247#off_by_one | visible_bug | B | B |
| Mbpp/256#off_by_one | visible_bug | B | B |
| Mbpp/260#wrong_return | visible_bug | B | B |
| Mbpp/264#arith_op | visible_bug | B | B |
| Mbpp/290#off_by_one | visible_bug | B | B |
| Mbpp/296#off_by_one | visible_bug | B | B |
| Mbpp/3#remove_branch | visible_bug | B | B |
| Mbpp/306#off_by_one | visible_bug | B | B |
| Mbpp/404#wrong_return | visible_bug | B | B |
| Mbpp/433#comparison_flip | visible_bug | B | B |
| Mbpp/435#remove_branch | visible_bug | . | . |
| Mbpp/436#comparison_flip | visible_bug | B | B |
| Mbpp/448#remove_branch | visible_bug | B | B |
| Mbpp/453#wrong_return | visible_bug | B | B |
| Mbpp/468#arith_op | visible_bug | B | B |
| Mbpp/559#off_by_one | visible_bug | B | B |
| Mbpp/567#comparison_flip | visible_bug | . | B |
| Mbpp/576#comparison_flip | visible_bug | B | B |
| Mbpp/577#wrong_return | visible_bug | B | B |
| Mbpp/589#remove_branch | visible_bug | . | . |
| Mbpp/6#comparison_flip | visible_bug | . | . |
| Mbpp/602#arith_op | visible_bug | B | B |
| Mbpp/605#comparison_flip | visible_bug | B | B |
| Mbpp/620#off_by_one | visible_bug | B | B |
| Mbpp/622#off_by_one | visible_bug | B | B |
| Mbpp/66#comparison_flip | visible_bug | B | B |
| Mbpp/68#off_by_one | visible_bug | B | B |
| Mbpp/69#arith_op | visible_bug | B | B |
| Mbpp/71#comparison_flip | visible_bug | . | . |
| Mbpp/721#arith_op | visible_bug | B | B |
| Mbpp/722#off_by_one | visible_bug | B | B |
| Mbpp/733#comparison_flip | visible_bug | B | B |
| Mbpp/741#off_by_one | visible_bug | B | B |
| Mbpp/745#off_by_one | visible_bug | B | B |
| Mbpp/751#off_by_one | visible_bug | B | B |
| Mbpp/755#comparison_flip | visible_bug | B | B |
| Mbpp/757#off_by_one | visible_bug | . | B |
| Mbpp/763#off_by_one | visible_bug | B | B |
| Mbpp/782#off_by_one | visible_bug | B | B |
| Mbpp/784#arith_op | visible_bug | B | B |
| Mbpp/790#off_by_one | visible_bug | B | B |
| Mbpp/803#remove_branch | visible_bug | B | B |
| Mbpp/809#comparison_flip | visible_bug | B | B |
| Mbpp/84#bool_op | visible_bug | B | B |
| Mbpp/92#wrong_return | visible_bug | B | B |
| Mbpp/300#off_by_one | out_of_spec | B | B |
