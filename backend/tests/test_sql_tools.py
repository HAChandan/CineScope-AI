"""Tests for the SQL tools against the real dvdrental database (marker: db)."""

import json

import pytest

from app.db import sql_tools
from app.db.connection import Pools

pytestmark = pytest.mark.db

BASE_TABLES = {
    "actor",
    "address",
    "category",
    "city",
    "country",
    "customer",
    "film",
    "film_actor",
    "film_category",
    "inventory",
    "language",
    "payment",
    "rental",
    "staff",
    "store",
}


async def test_list_tables_has_all_tables_and_views(db_pools: Pools) -> None:
    tables = await sql_tools.list_tables()
    assert BASE_TABLES <= set(tables)
    assert "sales_by_film_category" in tables


async def test_schema_summary_has_all_15_tables(db_pools: Pools) -> None:
    summary = await sql_tools.get_schema_summary()
    for table in BASE_TABLES:
        assert f"\n{table}(" in summary or summary.startswith(f"Tables:\n{table}(")
    assert "film_id PK" in summary
    assert "language_id FK->language" in summary
    for hidden in ("password", "picture", "fulltext"):
        assert hidden not in summary


async def test_table_schema_has_types_keys_and_samples(db_pools: Pools) -> None:
    text = await sql_tools.get_table_schema(["film", "staff", "nope"])
    assert "TABLE film" in text
    assert "rental_rate numeric(4,2)" in text
    assert "[PK]" in text
    assert "FK->language.language_id" in text
    assert "sample rows:" in text
    assert "password" not in text and "fulltext" not in text
    assert "Unknown tables (ignored): nope" in text


async def test_data_date_range(db_pools: Pools) -> None:
    rng = await sql_tools.get_data_date_range()
    assert rng["rental_min"] and rng["rental_min"].startswith("2005")
    assert rng["payment_max"] and rng["payment_max"].startswith("2007")


async def test_run_query_returns_rows(db_pools: Pools) -> None:
    result = await sql_tools.run_query("SELECT title FROM film LIMIT 5")
    assert result["error"] is None
    assert result["columns"] == ["title"]
    assert result["row_count"] == 5


async def test_run_query_is_json_safe(db_pools: Pools) -> None:
    result = await sql_tools.run_query(
        "SELECT rental_rate, rating, special_features, last_update FROM film LIMIT 3"
    )
    assert result["error"] is None
    json.dumps(result)  # must not raise
    assert isinstance(result["rows"][0][0], float)


async def test_run_query_applies_row_limit(db_pools: Pools) -> None:
    result = await sql_tools.run_query("SELECT rental_id FROM rental")
    assert result["error"] is None
    assert result["row_count"] == 200


async def test_run_query_db_error_is_returned(db_pools: Pools) -> None:
    result = await sql_tools.run_query("SELECT nonexistent FROM film")
    assert result["error"] and "nonexistent" in result["error"]
    assert result["rows"] == []


async def test_run_query_guard_error_is_returned(db_pools: Pools) -> None:
    result = await sql_tools.run_query("DELETE FROM film")
    assert result["error"] and "Only SELECT" in result["error"]
