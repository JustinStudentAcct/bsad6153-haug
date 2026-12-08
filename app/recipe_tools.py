"""Fixed, bounded recipe tools shared by the chatbot and its traces."""

import math
import os
from contextlib import contextmanager
from datetime import date

import psycopg
from psycopg.rows import dict_row

DEFAULT_FRESHNESS_HOURS = 192
MAX_ROWS = 20


@contextmanager
def reader_connection():
    with psycopg.connect(
        os.environ["APP_DATABASE_URL"], connect_timeout=10, row_factory=dict_row,
    ) as connection:
        connection.read_only = True
        if connection.execute("select current_user as role").fetchone()["role"] != "app_reader":
            raise psycopg.OperationalError("Expected app_reader")
        connection.execute("set local statement_timeout = '10s'")
        connection.execute("set local time zone 'UTC'")
        yield connection


def freshness_hours():
    try:
        hours = float(os.environ.get("FRESHNESS_HOURS", DEFAULT_FRESHNESS_HOURS))
    except ValueError:
        return DEFAULT_FRESHNESS_HOURS
    return hours if math.isfinite(hours) and hours > 0 else DEFAULT_FRESHNESS_HOURS


def _rows(query, params, connection=None):
    if connection is not None:
        return connection.execute(query, params).fetchall()
    with reader_connection() as connection:
        return connection.execute(query, params).fetchall()


def _text(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 100:
        raise ValueError("Use a nonempty text value of at most 100 characters.")
    if any(ord(char) < 32 for char in value):
        raise ValueError("Text must be on a single line.")
    return value.strip()


def _labels(values, maximum, *, normalize=False):
    if not isinstance(values, list) or len(values) > maximum:
        raise ValueError(f"Use a list of up to {maximum} labels.")
    values = [_text(value) for value in values]
    if normalize:
        values = [" ".join(value.casefold().split()) for value in values]
    return list(dict.fromkeys(values))


def _limit(value):
    if type(value) is not int or not 1 <= value <= MAX_ROWS:
        raise ValueError(f"Use an integer limit from 1 to {MAX_ROWS}.")
    return value


def search_recipes(
    name=None, categories=None, countries=None, with_photos=False,
    modified_from=None, modified_through=None, limit=8,
):
    name = _text(name) if name is not None else ""
    categories = _labels([] if categories is None else categories, 5)
    countries = _labels([] if countries is None else countries, 5)
    if type(with_photos) is not bool:
        raise ValueError("with_photos must be true or false.")
    start = date.fromisoformat(_text(modified_from)) if modified_from is not None else None
    end = date.fromisoformat(_text(modified_through)) if modified_through is not None else None
    if start and end and start > end:
        raise ValueError("The start date must be on or before the end date.")
    dated = start is not None or end is not None
    return _rows(
        """
        with matches as (
            select meal_id, name, category, country, image_url, source_modified_at,
                   row_number() over (partition by category order by name, meal_id) as category_rank,
                   count(*) over () as total_matches
            from public.recipes
            where strpos(lower(name), lower(%s)) > 0
              and (cardinality(%s::text[]) = 0 or category = any (%s))
              and (cardinality(%s::text[]) = 0 or country = any (%s))
              and (not %s or image_url is not null)
              and (%s::date is null or source_modified_at >= %s::date)
              and (%s::date is null or source_modified_at < %s::date + interval '1 day')
        )
        select meal_id, name, category, country, image_url, source_modified_at, total_matches
        from matches
        order by case when %s then source_modified_at end desc nulls last,
                 case when %s then category_rank end, name, meal_id
        limit %s
        """,
        (name, categories, categories, countries, countries, with_photos,
         start, start, end, end, dated, len(categories) > 1 and not dated, _limit(limit)),
    )


def match_pantry(ingredients, category=None, order_by="fewest_other_ingredients", limit=8, *, connection=None):
    keys = _labels(ingredients, 12, normalize=True)
    if not keys:
        raise ValueError("Give at least one ingredient.")
    if order_by not in ("fewest_other_ingredients", "name"):
        raise ValueError("Sort by fewest_other_ingredients or name.")
    category = _text(category) if category is not None else None
    return _rows(
        """
        with matches as (
            select r.meal_id, r.name, r.category, r.image_url,
                   count(distinct ri.ingredient_key) filter (
                       where not (ri.ingredient_key = any (%s::text[]))
                   ) as other_ingredients
            from public.recipes as r
            join public.recipe_ingredients as ri on ri.recipe_id = r.recipe_id
            where (%s::text is null or r.category = %s)
            group by r.recipe_id
            having count(distinct ri.ingredient_key) filter (
                where ri.ingredient_key = any (%s::text[])
            ) = %s
        )
        select *, count(*) over () as total_matches from matches
        order by case when %s then other_ingredients end, name, meal_id
        limit %s
        """,
        (keys, category, category, keys, len(keys), order_by == "fewest_other_ingredients", _limit(limit)),
        connection,
    )


def get_recipe_ingredients(name=None, exclude=None, *, meal_id=None, connection=None):
    if (name is None) == (meal_id is None):
        raise ValueError("Give exactly one recipe name or meal ID.")
    name = _text(name) if name is not None else None
    meal_id = _text(meal_id) if meal_id is not None else None
    excluded = _labels([] if exclude is None else exclude, 20, normalize=True)
    # A recipe has at most 20 ingredient slots. Bound ambiguous title matches too.
    return _rows(
        """
        with matches as (
            select recipe_id, meal_id, name, count(*) over () as matching_recipes
            from public.recipes
            where case when %s::text is not null then meal_id = %s
                       else strpos(lower(name), lower(%s)) > 0 end
            order by (lower(name) = lower(%s)) desc, name, meal_id
            limit %s
        )
        select r.meal_id, r.name, r.matching_recipes, ri.slot_number,
               i.name as ingredient, ri.measure
        from matches as r
        left join public.recipe_ingredients as ri
            on ri.recipe_id = r.recipe_id and not (ri.ingredient_key = any (%s::text[]))
        left join public.ingredients as i on i.ingredient_key = ri.ingredient_key
        order by r.name, r.meal_id, ri.slot_number
        """,
        (meal_id, meal_id, name, name, 2, excluded),
        connection,
    )


_MISSING_MEASURES = """
    select r.meal_id, r.name, count(*) as missing_measures,
           array_agg(i.name order by ri.slot_number) as ingredients_to_check,
           array_agg(ri.slot_number order by ri.slot_number) as affected_slots,
           count(*) over () as total_matches
    from public.recipes as r
    join public.recipe_ingredients as ri on ri.recipe_id = r.recipe_id
    join public.ingredients as i on i.ingredient_key = ri.ingredient_key
    where ri.measure is null
    group by r.recipe_id
    order by missing_measures desc, r.name, r.meal_id limit %s
"""

_FEWEST_INGREDIENTS = """
    select r.meal_id, r.name, count(distinct ri.ingredient_key) as ingredient_count
    from public.recipes as r
    join public.recipe_ingredients as ri on ri.recipe_id = r.recipe_id
    where r.category = %s
    group by r.recipe_id
    order by ingredient_count, r.name, r.meal_id limit %s
"""

_COMMON_INGREDIENTS = """
    select i.ingredient_key, i.name, count(distinct r.meal_id) as recipe_count,
           (array_agg(distinct r.meal_id order by r.meal_id))[:20] as supporting_ids
    from public.ingredients as i
    join public.recipe_ingredients as ri on ri.ingredient_key = i.ingredient_key
    join public.recipes as r on r.recipe_id = ri.recipe_id
    group by i.ingredient_key
    order by recipe_count desc, i.ingredient_key limit %s
"""

_COUNTRY_COUNTS = """
    select labels.country, count(r.recipe_id) as recipe_count,
           (array_agg(r.meal_id order by r.meal_id) filter (where r.meal_id is not null))[:20]
               as supporting_ids
    from unnest(%s::text[]) as labels(country)
    left join public.recipes as r
        on r.country = labels.country and (%s::text is null or r.category = %s)
        and (not %s or r.image_url is not null)
    group by labels.country
    order by recipe_count desc, labels.country limit %s
"""


def get_catalog_stats(metric, category=None, countries=None, with_photos=False, limit=8):
    limit = _limit(limit)
    if type(with_photos) is not bool:
        raise ValueError("with_photos must be true or false.")
    category = _text(category) if category is not None else None
    countries = _labels([] if countries is None else countries, 5)
    if metric == "country_counts" and countries and limit >= len(countries):
        return _rows(_COUNTRY_COUNTS, (countries, category, category, with_photos, limit))
    if countries or with_photos:
        raise ValueError("Country counts need 1 to 5 country labels and a limit that fits them.")
    if metric == "fewest_ingredients" and category:
        return _rows(_FEWEST_INGREDIENTS, (category, limit))
    if metric == "missing_measures" and category is None:
        return _rows(_MISSING_MEASURES, (limit,))
    if metric == "common_ingredients" and category is None:
        return _rows(_COMMON_INGREDIENTS, (limit,))
    raise ValueError("Use a supported metric and its documented filters.")


def get_data_freshness():
    return _rows(
        """
        select
            (select run_id from public.sync_runs where status = %s
             order by finished_at desc, run_id limit 1) as run_id,
            max(finished_at) as last_success,
            extract(epoch from (now() - max(finished_at))) / 3600 as age_hours,
            coalesce(sum(records_inserted) filter (where finished_at >= now() - interval '7 days'), 0)
                as recipes_added,
            coalesce(sum(records_updated) filter (where finished_at >= now() - interval '7 days'), 0)
                as recipes_updated,
            count(*) filter (where finished_at >= now() - interval '7 days') as successful_runs_last_7_days,
            (array_agg(run_id order by finished_at desc, run_id)
                filter (where finished_at >= now() - interval '7 days'))[:20] as supporting_ids
        from public.sync_runs where status = %s
        """,
        ("success", "success"),
    )


def _schema(function, description, properties, required=()):
    return {
        "type": "function",
        "function": {
            "name": function.__name__,
            "description": description,
            "parameters": {
                "type": "object", "properties": properties, "required": list(required),
                "additionalProperties": False,
            },
        },
    }


def _list_of_text(maximum, description):
    return {"type": "array", "items": {"type": "string"}, "maxItems": maximum, "description": description}


_LIMIT = {"type": "integer", "minimum": 1, "maximum": MAX_ROWS, "description": "Maximum rows, default 8."}
_CATEGORY = {"type": "string", "description": "Exact TheMealDB category label, e.g. Chicken or Dessert."}
_COUNTRIES = _list_of_text(5, "Exact country labels, e.g. Italy, Spain, Cambodia.")
_PHOTOS = {"type": "boolean", "description": "Require a stored photo URL, default false."}
TOOL_FUNCTIONS = {
    function.__name__: function for function in (
        search_recipes, match_pantry, get_recipe_ingredients, get_catalog_stats, get_data_freshness,
    )
}
TOOLS = [
    _schema(search_recipes, "Browse recipe names and photo URLs. Date filters use TheMealDB modification dates "
            "and sort newest first. For Carbonara lookup try a distinctive title fragment such as carbonara.", {
        "name": {"type": "string", "description": "Case-insensitive title fragment."},
        "categories": _list_of_text(5, "Exact category labels, e.g. Chicken, Pasta, Seafood."),
        "countries": _COUNTRIES, "with_photos": _PHOTOS,
        "modified_from": {"type": "string", "format": "date", "description": "Inclusive start YYYY-MM-DD."},
        "modified_through": {"type": "string", "format": "date", "description": "Inclusive end YYYY-MM-DD."},
        "limit": _LIMIT,
    }),
    _schema(match_pantry, "Find recipes using every specified ingredient with exact normalized names. "
            "Use for category plus ingredient searches too.", {
        "ingredients": _list_of_text(12, "Ingredient names e.g. eggs, rice, garlic. Preserve singular/plural."),
        "category": _CATEGORY, "limit": _LIMIT,
        "order_by": {"type": "string", "enum": ["fewest_other_ingredients", "name"],
                     "description": "Default fewest_other_ingredients for pantry ranking. "
                                    "Use name for a plain recipe list with no ranking requested."},
    }, ("ingredients",)),
    _schema(get_recipe_ingredients, "Get ingredient slots and original measures for a recipe title fragment. "
            "Returns up to two matching recipes. For shopping lists pass the ingredients already on hand as exclude.", {
        "name": {"type": "string", "description": "Distinctive title fragment, e.g. carbonara or Acaraje."},
        "exclude": _list_of_text(20, "Exact ingredient names to leave off the shopping list."),
    }, ("name",)),
    _schema(get_catalog_stats, "Get one catalog statistic. missing_measures lists missing quantities and names; "
            "fewest_ingredients requires category; common_ingredients ranks names by distinct recipe count; "
            "country_counts requires countries and optionally filters category and photos (includes zeros).", {
        "metric": {"type": "string", "enum": [
            "missing_measures", "fewest_ingredients", "common_ingredients", "country_counts",
        ]},
        "category": _CATEGORY, "countries": _COUNTRIES, "with_photos": _PHOTOS, "limit": _LIMIT,
    }, ("metric",)),
    _schema(get_data_freshness, "Get the latest successful sync and separate totals for recipes added and updated "
            "by successful runs in the past seven days. Use only for sync questions.", {}),
]
