"""Run each Milestone 6 agent task twice and check it against independent catalog SQL."""

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from time import monotonic

from dotenv import load_dotenv

from app.dinner_agent import MAX_STEPS, TIMEOUT_SECONDS, run_dinner_agent
from app.recipe_tools import reader_connection

HERE = Path(__file__).resolve().parent


def reference(pantry, category):
    with reader_connection() as connection:
        ingredients = connection.execute(
            """select r.meal_id, r.name, x.slot_number, x.ingredient_key, i.name as ingredient, x.measure
               from public.recipes r
               join public.recipe_ingredients x using (recipe_id)
               join public.ingredients i using (ingredient_key)
               where r.category = %s order by r.meal_id, x.slot_number""",
            (category,),
        )
        by_meal = defaultdict(list)
        for row in ingredients:
            by_meal[row["meal_id"]].append(row)
    qualifying = []
    for meal_id, slots in by_meal.items():
        keys = {slot["ingredient_key"] for slot in slots}
        if set(pantry) <= keys:
            qualifying.append((len(keys.difference(pantry)), slots[0]["name"], meal_id))
    return by_meal[min(qualifying)[2]] if qualifying else []


def trial(task, attempt):
    pantry = task["pantry"].split("|")
    category = task["category"]
    expected = reference(pantry, category)
    started = monotonic()
    run = run_dinner_agent(pantry, category)
    elapsed = monotonic() - started
    with reader_connection() as connection:
        stored = connection.execute(
            """select r.status as run_status, r.steps, r.cost_usd, r.tokens_in, r.tokens_out,
                      p.proposal_id, p.status, p.content, p.evidence
               from public.agent_runs r left join public.agent_proposals p using (run_id)
               where r.run_id = %s""",
            (run.run_id,),
        ).fetchone()

    missing = [row for row in expected if row["ingredient_key"] not in pantry]
    meal_id = expected[0]["meal_id"] if expected else ""
    evidence = (stored or {}).get("evidence") or {}
    marks = {
        "expected_status": run.status == task["expected_status"] == ("proposed" if expected else "declined"),
        "trace_persisted": bool(stored and stored["run_status"] == run.status and stored["steps"] == run.steps),
        "limits": bool(stored and stored["cost_usd"] == stored["tokens_in"] == stored["tokens_out"] == 0
                       and len(run.steps) <= MAX_STEPS and elapsed <= TIMEOUT_SECONDS),
        "proposal": bool(stored and stored["proposal_id"] is None and run.reason == "no_match") if not expected else
        bool(stored and stored["status"] == "pending" and run.proposal_id == stored["proposal_id"]
             and meal_id == evidence.get("meal_id")
             and [row["slot_number"] for row in expected] == evidence.get("recipe_ingredient_slots")
             and [row["slot_number"] for row in missing] == evidence.get("shopping_slots")
             and stored["content"].splitlines()[0] == expected[0]["name"]
             and [line for line in stored["content"].splitlines() if line.startswith("• ")] ==
             [f"• {row['ingredient']} — {row['measure'] or 'quantity unlisted'}" for row in missing]),
    }
    return {
        "id": task["id"], "attempt": attempt, "run_id": run.run_id, "proposal_id": run.proposal_id,
        "status": run.status, "reason": run.reason, "expected_meal_id": meal_id,
        "actual_meal_id": evidence.get("meal_id", ""), "steps": len(run.steps),
        "cost_usd": stored["cost_usd"] if stored else "", "seconds": f"{elapsed:.3f}",
        "pass": all(marks.values()), "checks": json.dumps(marks),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "results" / "m6.csv")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new output file to preserve the previous run.")
    load_dotenv(HERE.parent / ".env")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with (HERE / "agent_tasks.csv").open(encoding="utf-8", newline="") as file:
        rows = [trial(task, attempt) for task in csv.DictReader(file) for attempt in (1, 2)]
    with args.output.open("x", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    for row in rows:
        print(f"{row['id']}/{row['attempt']}: {row['status']}, pass={row['pass']}, run={row['run_id']}")
    return int(not all(row["pass"] for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
