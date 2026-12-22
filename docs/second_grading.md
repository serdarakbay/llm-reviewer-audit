# Second grading of the reasons, by another model family

The [right-reason grades](right_reason_review.md) of the README finding were given by Claude, and Claude is also the
reviewer with the most right reasons. Here Gemini 4 Argon grades the same 54 `BUG` answers (22 bugs, neutral prompt).
It is still an AI, it grades 8 answers of its own, and Claude also decided which bugs are real. It does not replace a person.

## Plan, written before the run

- **Grader:** `gemini-4-argon`, `thinking_level: low`, temperature 0, prompt [grader_v1](../prompts/grader_v1.txt), one run. Only failed
  calls and unreadable answers are repeated, never a grade. Budget: $0.80.
- **It sees** the task, the code, an input that fails with the actual and the expected output
  ([failing_inputs.json](failing_inputs.json), each one checked by a test that runs the code), Claude's one-line note of the defect,
  and the answer. **It does not see** the reviewer, the writer, the first grade or the other answers. Writing style can still
  give a reviewer away.
- **Measures:** Cohen's kappa for right / not right (main) and for the three grades. The share of right reasons, strong reviewers
  (Claude, Flash, Argon) minus weak ones (Flash-Lite, Qwen): 59 points with the first grades. 95% intervals from 10,000 bootstrap
  samples of tasks (seed 42).
- **The README finding counts as weakened** if the gap falls below 30 points, if its interval includes 0, or if a weak reviewer
  gets as many right reasons as a strong one. With a right / not-right kappa below 0.6 the single grades count as unreliable.
- **Family favouring:** right / not-right changes that favour Gemini's or Claude's answers are counted. With so few answers
  only a strong bias would show.
- Every disagreement is published. The first grades stay as they are.
