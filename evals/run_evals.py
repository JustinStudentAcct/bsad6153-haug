"""Run the milestone 5 golden questions. Run as python -m evals.run_evals."""

import argparse
import csv
import json
import math
import os
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from time import sleep

import psycopg
from dotenv import load_dotenv

from app.chatbot import MODEL, ask
from app.recipe_tools import reader_connection
from evals.check_reference import QUESTIONS, read_questions

OUTPUT = QUESTIONS.parent / "results" / "m5.csv"
FIELDS = [
    "id", "question", "category", "source", "correct_behavior", "reference_sql",
    "reference_result", "reference_error", "reference_at_utc", "answer", "status", "tool_calls",
    "input_tokens", "output_tokens", "cost_usd", "response_seconds", "rate_limit_retries",
    "provider_error", "model", "grade", "grade_reason",
]


def capture_reference(sql):
    if not sql:
        return None, "", ""
    try:
        with reader_connection() as connection:
            captured_at = connection.execute("select transaction_timestamp() as captured_at").fetchone()
            rows = connection.execute(sql).fetchall()
            return rows, "", captured_at["captured_at"].isoformat()
    except psycopg.Error as error:
        return None, error.sqlstate or type(error).__name__, datetime.now(UTC).isoformat()


def evaluate(question):
    answer = ask(question["question"], rate_limit_retries=2)
    if answer.status == "configuration_error":
        raise ValueError("Groq rejected the API credentials or access to this model.")
    reference, reference_error, captured_at = capture_reference(question["reference_sql"])
    trace = asdict(answer)
    trace["tool_calls"] = json.dumps(trace["tool_calls"], ensure_ascii=False)
    trace["response_seconds"] = round(trace["response_seconds"], 3)
    trace["cost_usd"] = f"{trace['cost_usd']:.6f}"
    row = {field: trace.get(field, "") for field in FIELDS}
    row.update(
        question,
        answer=answer.display_text(),
        model=MODEL,
        reference_result=json.dumps(reference, ensure_ascii=False, default=str) if reference is not None else "",
        reference_error=reference_error,
        reference_at_utc=captured_at,
    )
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT, help="Path for a new CSV (default evals/results/m5.csv).")
    parser.add_argument("--ids", nargs="+", help="Run only these question IDs. Use a separate --output for pilot runs.")
    parser.add_argument("--delay", type=float, default=20, help="Seconds between questions (default 20).")
    args = parser.parse_args()
    if not math.isfinite(args.delay) or args.delay < 0:
        parser.error("--delay must be a finite nonnegative number.")
    if args.ids and args.output.resolve() == OUTPUT.resolve():
        parser.error("Use a separate --output for pilot runs.")
    if args.output.exists():
        parser.error("--output already exists. Pick a new path to preserve the earlier run and grades.")
    load_dotenv(QUESTIONS.parents[1] / ".env")
    missing = [name for name in ("GROQ_API_KEY", "APP_DATABASE_URL") if not os.environ.get(name)]
    if missing:
        parser.error(f"Missing configuration: {', '.join(missing)}.")

    try:
        questions = read_questions(QUESTIONS)
        if args.ids:
            available = {row["id"] for row in questions}
            unknown = set(args.ids) - available
            if unknown:
                parser.error(f"Unknown question IDs: {', '.join(sorted(unknown))}.")
            questions = [row for row in questions if row["id"] in args.ids]
        # Detect a bad database connection before spending provider requests.
        with reader_connection() as connection:
            connection.execute("select 1")

        results = []
        for index, question in enumerate(questions):
            if index:
                sleep(args.delay)
            result = evaluate(question)
            results.append(result)
            print(
                f"{question['id']}: {result['status']}, {result['response_seconds']:.3f}s"
                + (" (reference query failed)" if result["reference_error"] else ""),
                flush=True,
            )

        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(results)
    except psycopg.Error as error:
        parser.exit(1, f"Could not use APP_DATABASE_URL ({error.sqlstate or type(error).__name__}).\n")
    except (OSError, csv.Error, ValueError) as error:
        parser.exit(1, f"Evaluation stopped. {error}\n")
    print(f"Saved {len(results)} rows to {args.output}. Grade each row by hand.")
    return int(any(row["reference_error"] for row in results))


if __name__ == "__main__":
    raise SystemExit(main())
