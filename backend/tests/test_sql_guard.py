"""Tests for `validate_sql` (pure: no database or LLM needed)."""

import pytest

from app.db.sql_guard import validate_sql

LIMIT = 200


def ok(sql: str) -> str:
    result = validate_sql(sql, LIMIT)
    assert result.ok, result.error
    assert result.error is None
    return result.sql


def rejected(sql: str) -> str:
    result = validate_sql(sql, LIMIT)
    assert not result.ok, f"expected rejection, got: {result.sql}"
    assert result.error
    return result.error


# ---- allowed ----


def test_plain_select_passes_and_gets_limit() -> None:
    out = ok("SELECT title FROM film")
    assert out.upper().endswith("LIMIT 200")


def test_cte_passes() -> None:
    out = ok(
        "WITH rev AS (SELECT c.name, SUM(p.amount) AS total FROM payment p "
        "JOIN rental r ON r.rental_id = p.rental_id "
        "JOIN inventory i ON i.inventory_id = r.inventory_id "
        "JOIN film_category fc ON fc.film_id = i.film_id "
        "JOIN category c ON c.category_id = fc.category_id GROUP BY c.name) "
        "SELECT name, total FROM rev ORDER BY total DESC"
    )
    assert "LIMIT 200" in out.upper()


def test_union_passes_and_gets_limit() -> None:
    out = ok("SELECT first_name FROM actor UNION SELECT first_name FROM customer")
    assert out.upper().endswith("LIMIT 200")


def test_trailing_semicolon_allowed() -> None:
    assert ok("SELECT title FROM film LIMIT 5;") == "SELECT title FROM film LIMIT 5"


def test_small_limit_kept_and_text_unchanged() -> None:
    sql = "SELECT ROUND(SUM(amount)::numeric, 2) AS total FROM payment LIMIT 10"
    assert ok(sql) == sql


def test_count_star_on_film_allowed() -> None:
    ok("SELECT COUNT(*) FROM film")


def test_named_columns_on_staff_allowed() -> None:
    ok("SELECT s.first_name, s.last_name FROM staff s")


def test_like_with_percent_allowed() -> None:
    ok("SELECT title FROM film WHERE title ILIKE '%love%'")


# ---- LIMIT handling ----


def test_large_limit_is_lowered() -> None:
    out = ok("SELECT title FROM film LIMIT 5000")
    assert "LIMIT 200" in out.upper()
    assert "5000" not in out


def test_limit_all_is_replaced() -> None:
    out = ok("SELECT title FROM film LIMIT ALL")
    assert "LIMIT 200" in out.upper()


def test_large_fetch_first_is_lowered() -> None:
    out = ok("SELECT title FROM film FETCH FIRST 1000 ROWS ONLY")
    assert "1000" not in out
    assert "200" in out


def test_inner_limit_untouched_outer_added() -> None:
    out = ok("SELECT * FROM (SELECT title FROM film LIMIT 5000) t")
    assert out.upper().endswith("LIMIT 200")


# ---- rejected: statement shape ----


def test_multiple_statements_rejected() -> None:
    assert "one statement" in rejected("SELECT 1; SELECT 2")


def test_select_then_drop_rejected() -> None:
    rejected("SELECT 1; DROP TABLE film")


@pytest.mark.parametrize(
    "sql",
    [
        "DROP TABLE film",
        "DELETE FROM film WHERE film_id = 1",
        "UPDATE film SET title = 'x'",
        "INSERT INTO actor (first_name, last_name) VALUES ('a', 'b')",
        "TRUNCATE payment",
        "ALTER TABLE film ADD COLUMN x int",
        "CREATE TABLE t (id int)",
        "GRANT SELECT ON film TO public",
        "COPY film TO '/tmp/film.csv'",
        "SET search_path = public",
        "VACUUM film",
        "EXPLAIN ANALYZE SELECT 1",
    ],
)
def test_writes_and_ddl_rejected(sql: str) -> None:
    rejected(sql)


def test_data_modifying_cte_rejected() -> None:
    rejected("WITH d AS (DELETE FROM film RETURNING film_id) SELECT film_id FROM d")


def test_select_into_rejected() -> None:
    rejected("SELECT title INTO new_table FROM film")


def test_for_update_rejected() -> None:
    rejected("SELECT title FROM film FOR UPDATE")


def test_empty_and_garbage_rejected() -> None:
    rejected("")
    rejected("   ")
    rejected("SELEC title FRM film")


# ---- rejected: sensitive data ----


def test_staff_password_rejected() -> None:
    assert "staff.password" in rejected("SELECT password FROM staff")


def test_qualified_staff_password_rejected() -> None:
    assert "staff.password" in rejected("SELECT s.username, s.password FROM staff s")


def test_staff_picture_rejected() -> None:
    rejected("SELECT picture FROM staff")


def test_film_fulltext_rejected() -> None:
    rejected("SELECT title, fulltext FROM film")


def test_select_star_on_staff_and_film_rejected() -> None:
    rejected("SELECT * FROM staff")
    rejected("SELECT * FROM film")
    rejected("SELECT f.* FROM film f JOIN film_category fc ON fc.film_id = f.film_id")


def test_whole_row_reference_rejected() -> None:
    rejected("SELECT row_to_json(s) FROM staff s")


def test_select_star_on_other_table_allowed() -> None:
    ok("SELECT * FROM category")


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT tablename FROM pg_catalog.pg_tables",
        "SELECT usename FROM pg_user",
        "SELECT table_name FROM information_schema.tables",
    ],
)
def test_system_catalogs_rejected(sql: str) -> None:
    rejected(sql)


def test_dangerous_functions_rejected() -> None:
    rejected("SELECT pg_sleep(30)")
    rejected("SELECT pg_read_file('/etc/passwd')")


def test_added_limit_keeps_original_formatting() -> None:
    sql = (
        "SELECT c.name AS category,\n"
        "       ROUND(SUM(p.amount)::numeric, 2) AS total\n"
        "FROM payment p"
    )
    out = ok(sql)
    assert out == sql + "\nLIMIT 200"


def test_added_limit_survives_trailing_line_comment() -> None:
    out = ok("SELECT title FROM film -- all films")
    assert out.endswith("\nLIMIT 200")


def test_added_limit_with_offset_and_union() -> None:
    assert ok("SELECT title FROM film ORDER BY title OFFSET 10").endswith("\nLIMIT 200")
    assert ok("SELECT 1 AS x UNION ALL SELECT 2").endswith("\nLIMIT 200")
