# More real bugs, on new tasks: plan

Written on 2026-12-23, before any reviewer saw this set. Results will be added below, whatever they are.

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
