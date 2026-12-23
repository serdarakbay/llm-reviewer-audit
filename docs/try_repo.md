# Try reviewers on your own project

Back to the [README](../README.md). Example report: [toolz](example_try_repo.md).

## Why

Published scores may not hold for your code: the same reviewer (Gemini 3.8 Flash) flagged 13%, 30% and 45% of the correct code on
the three sets of this benchmark.

## Run it

You need Python 3.11+, git and a Python project whose tests pass.

```
pip install git+https://github.com/serdarakbay/llm-reviewer-audit
reviewbench try-repo path/to/project --bugs 20                                         # makes the bugs: no model, no key
reviewbench try-repo path/to/project --reviewers gemini,claude --judge gemini-argon    # reviews them
```

It asks before it runs changed code and before it calls a paid model, with a rough cost estimate where the price is known. Run
the same command again to continue a stopped run.

## What happens

1. It copies the project, without `.env`, `.git` and environments, and runs your tests there. Your files are never changed.
2. It changes one spot in one function at a time and keeps the change if your tests then fail. At most one bug per function; the
   six kinds of bugs are balanced.
3. Each reviewer sees the original and the buggy version of the function, with the imports, constants and signatures it uses from
   the same file. It never sees the tests.
4. The judge knows the injected change and the failing test, and grades whether each `BUG` names the defect. Take a judge from
   another model family than the reviewers, because LLM judges can favour their own.

`reviewer-trial/report.md` has the table, every bug with every answer, and the flags on your unchanged code. Some of those may be real
bugs that your tests miss.

## Models and keys

- Built in: `gemini`, `gemini-lite`, `gemini-argon` (`GEMINI_API_KEY`), `claude` (the Claude Code CLI, signed in), `ollama` (local).
- Your own: `reviewbench ui` opens a page on your computer. "Add your own model" takes any service or local server with an
  OpenAI-compatible API, with prices if you want to see the cost. The same page compares models on pasted code.
- Keys go into `.env` in `~/.reviewbench`, or in the folder of a checkout. The page asks only for the variable's name, and a key is sent
  only to that model's provider.

## Options

| option | meaning |
|---|---|
| `--tests "command"` | another test command than `pytest -x` |
| `--python path` | the Python that runs the tests; default: the project's `.venv`, else the one that runs the tool |
| `--out folder` | where samples, answers and the report go; default `reviewer-trial` |
| `--yes` | do not ask |

## Limits

- Python only, one function at a time: a bug that needs the whole project to be seen is not tested.
- Injected bugs are easier to find than real ones, so read the numbers as a comparison between reviewers, not as a promise.
- With 20 bugs only large differences mean anything.
- "Unchanged code" is taken as correct because your tests pass.
- The changed code really runs. Do not use it with tests that touch real services or files outside the project.
