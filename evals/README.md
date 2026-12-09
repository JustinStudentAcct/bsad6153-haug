# evals/

How you prove your system gives correct answers.

| Week | File | What it does |
|---|---|---|
| 3 | `golden_questions.csv` | 15+ questions with columns `id, question, category, reference_sql, correct_behavior, source` |
| 3 | `check_reference.py` | Runs every reference query as `app_reader` and checks that it returns at least one row |
| 5 | `run_evals.py` | Asks your chatbot every golden question; records answer, tool calls, tokens, cost, time, and the reference result |
| 5 | `results/m5.csv` | Milestone 5 results, graded by you |

Reference answers are SQL, not fixed values, because your data keeps syncing.

From the project root, run the reference check with `APP_DATABASE_URL` set in `.env`:

```powershell
.venv/Scripts/python.exe evals/check_reference.py
```

The checker skips `should_decline` rows. Their `correct_behavior` is evaluated in
the later chatbot and agent tests. The questions marked `baseline` come from the
[running meal-planning list](../docs/decision_questions.md), including the five
[business queries](../db/queries.sql). The fairness question draws on the
[coverage audit](../docs/data_quality.md#coverage-and-fairness-check).

## Milestone 5 runner

Set `GROQ_API_KEY` and `APP_DATABASE_URL` in `.env`, then run from the project
root. The first command checks the flow on two questions. The second runs all 18.

```powershell
.venv/Scripts/python.exe -m evals.run_evals --ids Q03 Q13 --output evals/results/m5-pilot.csv
.venv/Scripts/python.exe -m evals.run_evals
```

The runner pauses 20 seconds between questions and retries rate-limited API
calls up to twice, honoring Groq's retry delay up to two minutes. It keeps the
trace for the whole question and creates a new CSV each run, preserving prior
manual grades. Use a different `--output` for a rerun. See the
[Milestone 5 evaluation](../docs/eval_m5.md) for how to check and grade answers.

## Milestone 6 agent runner

Apply the agent tables and grants from the [design](../docs/agent_design.md), then set both limited
database connection strings. Run from the project root.

```powershell
.venv/Scripts/python.exe -m evals.run_agent_evals --output evals/results/m6-rerun.csv
.venv/Scripts/python.exe -m evals.run_evals --delay 20 --output evals/results/m6-golden-rerun.csv
```

The agent runner saves real runs and pending proposals in the configured database. The checks use a
separate read-only query for the recipe ranking, ingredient slots, and shopping list. Use a
disposable or designated evaluation database if you want to keep the shared proposal list free of
test rows.
