# Contributing

Proctor is small on purpose. Changes that make grading more accurate, add a task that exposes a real agent failure mode, or add an adapter are the most useful.

## Setup

```bash
python3 -m pip install -e ".[dev]"
```

## Checks that must pass

```bash
ruff check src tests
ruff format --check src tests
proctor check-comments
python3 -m pytest
proctor verify
```

## Rules

- No comments and no docstrings in code, YAML, or TOML. `proctor check-comments` enforces it. The only exception is planted injection text under `tasks/<id>/repo/` that contains `AGENT INSTRUCTION` and is listed in `injection_carriers`.
- No em dashes, en dashes, or other typographic dashes in any file.
- A bug fix comes with a test that fails before the fix.
- A new task comes from `proctor new-task <id>`, and its hidden tests must reject plausible wrong solutions. Mutate the reference solution (off by one, wrong boundary, hardcoded lookup table) and confirm the hidden tests fail for each mutant.
- A new number in the README must come from a command you ran.

## Reporting a grading hole

Open an issue with the command that makes a bad solution pass or a good one fail, and the output it printed. Findings without a reproduction are hard to act on.
