# More real bugs, on new tasks: plan

Written on 2026-12-23, before any reviewer saw this set. The [results](#results) were added on the same day, after the run.

**Why:** the 46 real bugs so far come from only 31 tasks, and many are easy for strong reviewers. This set has new tasks, and its main
result uses only the bugs that are hard to see.

## The set

- **Writer:** Qwen 3.5 9B (local) solves 300 BigCodeBench tasks, drawn with seed 42 from the tasks used for `samples_v3`. In the pilot of
  100 tasks it made three times as many real bugs as Flash-Lite, so it was chosen.
- **Tests** run in a container without network. 3 tasks are dropped because the reference solution fails there.
- **Classes** for every failing solution, as for the earlier sets: writer bug (it breaks a sentence or an example of the task),
  reference bug, arguable. Claude sets them and confirms each writer bug by running the code.
- **Second opinion:** Gemini 3.8 Flash classes the same failures. It sees the task, the code and the test output, not the writer or Claude's
  class. **Only failures that both call a writer bug are used.** The disagreements are published.
- **Narrow or broad:** a bug is *narrow* if fewer than half of the task's tests fail, otherwise *broad*. The test run decides, not a reader.
  (On the 21 pilot bugs this agrees with a separate reading by another AI agent in 19 cases.)
- **Correct code:** as many passing solutions as writer bugs, drawn with seed 42.
- **Comments are removed** from all code, because the writer sometimes discusses its own mistake in them. Docstrings stay.

## The run

Claude Sonnet 5.5, Gemini 3.8 Flash, Gemini 4 Argon, Gemini 3.5 Flash-Lite and Qwen 3.5 9B, prompt `neutral_v1`, one call per sample.

Every `BUG` answer on a narrow bug is graded for its reason (right / partial / wrong) by Gemini 4 Argon with
[grader_v1](../prompts/grader_v1.txt), which sees the failing test and the defect but not the reviewer. Claude grades the same answers; both
grades and their agreement are published, and the main result uses Argon's. On broad bugs only the verdict is counted.

## What is compared

1. **Main:** right reasons on the narrow bugs, per reviewer, as a share of all narrow bugs. Exact McNemar for the 10 pairs of reviewers on the
   same bugs, Holm-adjusted.
2. Right reasons per `BUG` verdict on the narrow bugs: Claude, Flash and Argon together against Flash-Lite and Qwen together. The groups
   are those of the first finding. Interval: 95%, bootstrap over tasks (seed 42).
3. The same without Qwen, which reviews its own code here.
4. False alarms on the passing solutions, as for the other sets.

**The first finding counts as weakened** if in point 2 the gap is below 30 points or its interval includes 0.

## Known limits

- All judgements are by AIs: Claude, Flash and Argon are also reviewers. No person has checked them.
- Only bugs that two AIs find clear are used, so subtle or debatable bugs are missing.
- One writer, a weak one. Its bugs need not look like those of a strong model.
- The tasks are public and may be in the models' training data.

## Results

2026-12-23. 112 samples, 560 answers, no failed call. `python -m reviewbench.new_tasks compare` prints every number again from the logged
answers. Cost: $1.98 (Flash as classer 0.26, Gemini reviewers 1.00, Argon as grader 0.72), plus 112 Claude calls on a subscription.

**The set.** Of 297 solutions 156 pass and 141 fail. Claude calls 66 of the failures writer bugs, Gemini Flash agrees on 56 (kappa 0.66 for
bug / no bug). 17 of the 56 are narrow. Flash calls 14 others writer bugs that Claude calls arguable; they are not used.

| reviewer | narrow bugs: said `BUG` | right reason | broad bugs: said `BUG` | said `BUG` on passing code |
|---|---|---|---|---|
| Gemini 3.8 Flash | 17 of 17 | **16** | 39 of 39 | 16 of 56 |
| Gemini 4 Argon | 17 of 17 | **16** | 39 of 39 | 35 of 56 |
| Claude Sonnet 5.5 | 16 of 17 | **14** | 39 of 39 | 19 of 56 |
| Gemini 3.5 Flash-Lite | 15 of 17 | **8** | 33 of 39 | 18 of 56 |
| Qwen 3.5 9B (local, also the writer) | 14 of 17 | **2** | 35 of 39 | 31 of 56 |

1. **Main comparison.** Each strong reviewer names significantly more narrow bugs than Qwen (Holm p ≤ 0.004). Flash and Argon name 8 bugs that
   Flash-Lite misses and miss none that it names, but this is just not significant after the adjustment (Holm p = 0.055). The strong three
   cannot be told apart.
2. **Right reasons per `BUG`:** 46 of 50 for Claude, Flash and Argon, 10 of 29 for Flash-Lite and Qwen. Gap 58 points [38, 76].
3. **Without Qwen:** gap 39 points [13, 65].
4. **False alarms** are high for everyone on this set, and highest for Argon. These flags were not checked: passing code can hold bugs that the
   tests miss, and Qwen wrote it.

**The first finding is not weakened** by the rule above: the gap is over 30 points and its interval excludes 0, also without Qwen.

**Second grader.** Claude graded the same 79 answers without seeing the reviewers' names, and committed its grades before reading Argon's. 74
of 79 grades are the same (kappa 0.90 for right / not right). With Claude's grades: Flash 16, Argon 16, Claude 14, Flash-Lite 9, Qwen 4; gap 47
points [26, 68], without Qwen 32 [8, 57]. The five disagreements:

| task | reviewer | Claude | Argon |
|---|---|---|---|
| 351 | Qwen | right | partial |
| 526 | Qwen | partial | wrong |
| 627 | Flash-Lite | right | partial |
| 627 | Qwen | right | partial |
| 890 | Qwen | partial | wrong |

**No reviewer names the bug of task 346.** The code raises an error for a non-zero exit code instead of returning it. All five say `BUG`, but
about something else: that the code also waits when it should not. That is a fair remark about the code, and not the bug that the tests catch.

Data: [samples](../data/natural_bcb_qwen_v1.jsonl), [classes by Claude](natural_bcb_qwen_v1_adjudication.json), and in
[results/new-tasks-v1](../results/new-tasks-v1) the test output, the classes by Flash, all answers and both sets of grades.
