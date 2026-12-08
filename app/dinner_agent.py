"""Bounded pantry-to-proposal workflow and database review actions."""

import os
from contextlib import contextmanager
from dataclasses import dataclass, field
from time import monotonic

import psycopg
from psycopg import IsolationLevel
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .recipe_tools import get_recipe_ingredients, match_pantry

MAX_PANTRY_ITEMS = 12
MAX_INPUT_LENGTH = 100
MAX_STEPS = 5
TIMEOUT_SECONDS = 15
GOAL = "Draft a catalog dinner and its shopping checklist."
MESSAGES = {
    "proposed": "Dinner proposal ready for review.",
    "empty_pantry": "Select at least one pantry ingredient.",
    "invalid_input": "Choose up to 12 catalog ingredients and one optional category.",
    "no_match": "No catalog recipe uses all the selected ingredients with those filters.",
    "invalid_evidence": "The ingredient evidence could not be verified. No proposal was saved.",
    "limit": "The run reached its time or step limit.",
    "database_error": "The dinner agent is temporarily unavailable.",
}


class RunLimit(Exception):
    pass


class InvalidEvidence(Exception):
    pass


@contextmanager
def _connect(variable, role, *, autocommit=False):
    with psycopg.connect(os.environ[variable], connect_timeout=3, row_factory=dict_row,
                         autocommit=autocommit) as connection:
        if connection.execute("select current_user as role").fetchone()["role"] != role:
            raise psycopg.OperationalError("Unexpected database role")
        yield connection


@dataclass
class Run:
    deadline: float
    progress: object
    run_id: int | None = None
    proposal_id: int | None = None
    status: str = "failed"
    reason: str = "database_error"
    steps: list = field(default_factory=list)

    def check_time(self):
        remaining = int((self.deadline - monotonic()) * 1000)
        if remaining <= 0:
            raise RunLimit
        return remaining

    def add_step(self, name, decision, **details):
        if len(self.steps) >= MAX_STEPS:
            raise RunLimit
        self.steps.append({"name": name, "decision": decision, **details})
        self.progress(name)


class RunQueries:
    def __init__(self, run, connection):
        self.run = run
        self.connection = connection

    def execute(self, sql, params=()):
        remaining = self.run.check_time()
        self.connection.execute("select set_config('statement_timeout', %s, false)", (str(remaining),))
        self.run.check_time()
        return self.connection.execute(sql, params)


def _terminal(run, queries, status, reason):
    _write_terminal(queries, run, status, reason)
    run.status, run.reason = status, reason


def _write_terminal(queries, run, status, reason):
    queries.execute(
        """update public.agent_runs
           set status = %s, finished_at = clock_timestamp(), steps = %s
           where run_id = %s and status = 'running'""",
        (status, Jsonb(run.steps), run.run_id),
    )


def _checkpoint(queries, run):
    queries.execute("update public.agent_runs set steps = %s where run_id = %s",
                    (Jsonb(run.steps), run.run_id))


def _validated_pantry(queries, ingredients, category):
    def valid(value):
        return (isinstance(value, str) and 0 < len(value) <= MAX_INPUT_LENGTH
                and bool(value.strip()) and all(char.isprintable() for char in value))

    if (not isinstance(ingredients, (list, tuple)) or len(ingredients) > MAX_PANTRY_ITEMS
            or not all(map(valid, ingredients)) or (category is not None and not valid(category))):
        raise ValueError
    pantry = list(dict.fromkeys(" ".join(value.casefold().split()) for value in ingredients))
    if pantry:
        known = queries.execute(
            """select (select count(*) from public.ingredients where ingredient_key = any (%s)) = %s
                  and (%s::text is null or exists (select 1 from public.recipes where category = %s))
                  as valid""",
            (pantry, len(pantry), category, category),
        ).fetchone()
        if not known["valid"]:
            raise ValueError
    return pantry


def _verified_recipe(queries, selected, ingredient_rows, pantry, category):
    rows = queries.execute(
        """select r.meal_id, r.name, r.category, ri.slot_number, ri.ingredient_key,
                  i.name as ingredient, ri.measure
           from public.recipes as r
           join public.recipe_ingredients as ri using (recipe_id)
           join public.ingredients as i using (ingredient_key)
           where r.meal_id = %s order by ri.slot_number""",
        (selected["meal_id"],),
    ).fetchall()
    fields = ("meal_id", "name", "slot_number", "ingredient", "measure")
    cited = [tuple(row[key] for key in fields) for row in ingredient_rows]
    confirmed = [tuple(row[key] for key in fields) for row in rows]
    if (not rows or cited != confirmed or rows[0]["name"] != selected["name"]
            or (category is not None and rows[0]["category"] != category)
            or not set(pantry) <= {row["ingredient_key"] for row in rows}):
        raise InvalidEvidence
    return rows


def save_proposal(content, evidence, queries, run_id):
    """Insert only the three columns writable by agent_writer."""
    return queries.execute(
        """insert into public.agent_proposals (run_id, content, evidence)
           values (%s, %s, %s) returning proposal_id""",
        (run_id, content, Jsonb(evidence)),
    ).fetchone()["proposal_id"]


def _draft(queries, run, ingredients, category):
    run.add_step("validate_input", "Check pantry and category selections against the catalog.")
    try:
        pantry = _validated_pantry(queries, ingredients, category)
    except ValueError:
        run.steps[-1]["result"] = "Rejected malformed or unknown selections."
        _terminal(run, queries, "declined", "invalid_input")
        return
    run.steps[-1]["ingredient_count"] = len(pantry)
    if not pantry:
        _terminal(run, queries, "declined", "empty_pantry")
        return
    _checkpoint(queries, run)

    arguments = {"ingredients": pantry, "category": category, "limit": 1}
    run.add_step("match_pantry", "Rank exact pantry matches by fewest additional ingredients.",
                 arguments=arguments)
    matches = match_pantry(**arguments, connection=queries)
    run.steps[-1]["rows"] = matches
    if not matches:
        _terminal(run, queries, "declined", "no_match")
        return
    _checkpoint(queries, run)
    selected = matches[0]
    arguments = {"meal_id": selected["meal_id"]}
    run.add_step("get_recipe_ingredients", "Load ingredient slots for the selected meal ID.", arguments=arguments)
    ingredient_rows = get_recipe_ingredients(**arguments, connection=queries)
    run.steps[-1]["rows"] = ingredient_rows
    _checkpoint(queries, run)

    with queries.connection.transaction():
        run.add_step("verify_evidence", "Check the meal, ingredient slots, and pantry against the catalog.")
        try:
            rows = _verified_recipe(queries, selected, ingredient_rows, pantry, category)
        except InvalidEvidence:
            run.steps[-1]["result"] = "Rejected missing or inconsistent catalog evidence."
            _terminal(run, queries, "declined", "invalid_evidence")
            return
        missing = [row for row in rows if row["ingredient_key"] not in pantry]
        run.steps[-1]["result"] = "Verified"
        meal_id = selected["meal_id"]
        evidence = {
            "meal_id": meal_id,
            "recipe_ingredient_slots": [row["slot_number"] for row in rows],
            "shopping_slots": [row["slot_number"] for row in missing],
            "tool_calls": run.steps[1:4],
        }
        checklist = [f"• {row['ingredient']} — {row['measure'] or 'quantity unlisted'}" for row in missing]
        content = "\n".join([
            selected["name"], "", "Shopping checklist",
            *(checklist or ["All catalog ingredients are on your pantry list."]),
            "", "Check quantities for the ingredients you already have.",
        ])
        run.add_step("save_proposal", "Save the verified draft for human review.")
        proposal_id = save_proposal(content, evidence, queries, run.run_id)
        run.steps[-1]["proposal_id"] = proposal_id
        _terminal(run, queries, "proposed", "proposed")
    run.proposal_id = proposal_id


def run_dinner_agent(ingredients, category=None, *, progress=lambda step: None):
    run = Run(monotonic() + TIMEOUT_SECONDS, progress)
    try:
        with _connect("AGENT_DATABASE_URL", "agent_writer", autocommit=True) as connection:
            connection.isolation_level = IsolationLevel.REPEATABLE_READ
            queries = RunQueries(run, connection)
            run.run_id = queries.execute(
                "insert into public.agent_runs (status, goal) values ('running', %s) returning run_id",
                (GOAL,),
            ).fetchone()["run_id"]
            _draft(queries, run, ingredients, category)
        return run
    except (RunLimit, psycopg.errors.QueryCanceled):
        run.status, run.reason = "limited", "limit"
    except (KeyError, psycopg.Error):
        run.status, run.reason = "failed", "database_error"
    if run.steps:
        run.steps[-1]["error"] = MESSAGES[run.reason]
    if run.run_id is not None:
        try:
            with _connect("AGENT_DATABASE_URL", "agent_writer") as connection:
                connection.execute("set local statement_timeout = '3s'")
                _write_terminal(connection, run, run.status, run.reason)
        except (KeyError, psycopg.Error):
            # The last successful checkpoint remains available during a database outage.
            pass
    return run


def recent_runs():
    with _connect("APP_DATABASE_URL", "app_reader") as connection:
        connection.execute("set local statement_timeout = '3s'")
        return connection.execute(
            """select r.run_id, r.started_at, r.status as run_status, r.steps,
                      p.proposal_id, p.status, p.content, p.evidence, p.reviewed_at, p.reviewer_note
               from public.agent_runs as r left join public.agent_proposals as p using (run_id)
               where p.status = 'pending' or r.run_id in (
                   select run_id from public.agent_runs order by run_id desc limit 20
               )
               order by (p.status is not distinct from 'pending') desc, r.run_id desc"""
        ).fetchall()


def review_proposal(proposal_id, status, note):
    if status not in ("accepted", "rejected") or not isinstance(note, str) or len(note) > 500:
        raise ValueError("Choose a review decision and a note of up to 500 characters.")
    with _connect("APP_DATABASE_URL", "app_reader") as connection:
        connection.execute("set local statement_timeout = '3s'")
        return connection.execute(
            """update public.agent_proposals
               set status = %s, reviewed_at = clock_timestamp(), reviewer_note = %s
               where proposal_id = %s and status = 'pending'""",
            (status, note.strip() or None, proposal_id),
        ).rowcount == 1
