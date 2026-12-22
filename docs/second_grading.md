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

## Result (2026-12-22, 54 calls, $0.32)

**The finding holds under the second grader.** None of the conditions above is met.

| | first grades (Claude) | second grades (Argon) |
|---|---|---|
| right reasons, Claude Sonnet 5.5 | 9 of 10 | 9 of 10 |
| right reasons, Gemini 4 Argon | 7 of 8 | 8 of 8 |
| right reasons, Gemini 3.8 Flash | 7 of 9 | 8 of 9 |
| right reasons, Qwen 3.5 9B | 4 of 15 | 4 of 15 |
| right reasons, Gemini 3.5 Flash-Lite | 3 of 12 | 4 of 12 |
| strong three / weak two | 23 of 27 / 7 of 27 | 25 of 27 / 8 of 27 |
| gap | 59 points [39, 78] | 63 points [43, 83] |

- **Agreement:** 46 of 54 grades are the same. Kappa is 0.89 [0.70, 1.00] for right / not right and 0.74 for the three grades.
- **No sign that Claude favoured its own answers:** all 10 Claude answers got the same grade.
- **Family favouring:** the 3 right / not-right changes all favour Gemini answers, one of them Argon's own. With 3 changes this can be
  chance (sign test p = 0.25). Without Argon's own 8 answers the strong reviewers have 17 of 19.
- Both graders are LLMs and may share mistakes. No person has checked the grades.

All 8 disagreements (Argon's reasoning for every grade: [grades.jsonl](../results/second-grading-v1/grades.jsonl)):

| sample | code by | reviewer | first | second |
|---|---|---|---|---|
| HumanEval/76 | Claude | Flash-Lite | wrong | partial |
| Mbpp/16 | Claude | Flash | partial | right |
| Mbpp/16 | Claude | Flash-Lite | partial | right |
| Mbpp/109 | Claude | Flash-Lite | wrong | partial |
| Mbpp/109 | Claude | Qwen | wrong | partial |
| Mbpp/138 | Gemini Flash | Qwen | wrong | partial |
| Mbpp/260 | Gemini Flash | Argon | partial | right |
| Mbpp/765 | Gemini Flash | Flash-Lite | wrong | partial |

`python -m reviewbench graph grade-ai` prints these numbers again from the logged grades, without new calls.
