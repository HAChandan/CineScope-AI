"""Async tools the SQL Agent uses: schema discovery, data date range and safe query execution.

All of them use the read-only `dvd` pool. Schema metadata comes from `pg_catalog` rather than
`information_schema`: for a SELECT-only user, `information_schema.table_constraints` hides
primary and foreign keys, and `pg_catalog` shows them. `has_column_privilege` filters out
columns the user can't read (`staff.password`, `staff.picture`).

Results are JSON-safe and errors are returned as strings, never raised.
"""

import logging
from typing import TypedDict

import psycopg
from psycopg import sql as pgsql

from app.config import get_settings
from app.db.connection import get_pools
from app.db.serialization import JSONValue, to_json_safe
from app.db.sql_guard import validate_sql

logger = logging.getLogger(__name__)

# Never shown to the LLM, even though the guard/grants also block them.
_HIDDEN_COLUMNS = frozenset({"fulltext", "password", "picture"})
_SAMPLE_ROWS = 3
_SAMPLE_VALUE_MAX_CHARS = 60


class QueryResult(TypedDict):
    columns: list[str]
    rows: list[list[JSONValue]]  # JSON-safe, at most SQL_ROW_LIMIT rows
    row_count: int
    error: str | None


class ColumnInfo(TypedDict):
    name: str
    type: str


class TableInfo(TypedDict):
    table: str
    kind: str  # "table" | "view"
    columns: list[ColumnInfo]
    primary_key: list[str]
    foreign_keys: list[tuple[str, str, str]]  # (column, referenced table, referenced column)


# ---- caches (filled on first use; `clear_caches()` resets them) ----
_tables_cache: dict[str, TableInfo] | None = None
_summary_cache: str | None = None
_date_range_cache: dict[str, str | None] | None = None


def clear_caches() -> None:
    global _tables_cache, _summary_cache, _date_range_cache
    _tables_cache = _summary_cache = _date_range_cache = None


_COLUMNS_SQL = """
SELECT c.relname, c.relkind, a.attname, format_type(a.atttypid, a.atttypmod)
FROM pg_catalog.pg_attribute a
JOIN pg_catalog.pg_class c ON c.oid = a.attrelid
JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public'
  AND c.relkind IN ('r', 'v', 'm', 'p')
  AND a.attnum > 0
  AND NOT a.attisdropped
  AND has_column_privilege(c.oid, a.attnum, 'SELECT')
ORDER BY c.relname, a.attnum
"""

_CONSTRAINTS_SQL = """
SELECT c.relname,
       con.contype,
       a.attname,
       ref.relname AS ref_table,
       ra.attname  AS ref_column
FROM pg_catalog.pg_constraint con
JOIN pg_catalog.pg_class c ON c.oid = con.conrelid
JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
CROSS JOIN LATERAL unnest(con.conkey) WITH ORDINALITY AS k(attnum, ord)
JOIN pg_catalog.pg_attribute a ON a.attrelid = con.conrelid AND a.attnum = k.attnum
LEFT JOIN pg_catalog.pg_class ref ON ref.oid = con.confrelid
LEFT JOIN pg_catalog.pg_attribute ra
       ON ra.attrelid = con.confrelid AND ra.attnum = con.confkey[k.ord]
WHERE n.nspname = 'public' AND con.contype IN ('p', 'f')
ORDER BY c.relname, con.contype, k.ord
"""


async def _load_tables() -> dict[str, TableInfo]:
    """Read every readable table/view in `public` with columns, PK and FKs (cached)."""
    global _tables_cache
    if _tables_cache is not None:
        return _tables_cache

    tables: dict[str, TableInfo] = {}
    async with get_pools().dvd.connection() as conn:
        cur = await conn.execute(_COLUMNS_SQL)
        for relname, relkind, column, col_type in await cur.fetchall():
            info = tables.setdefault(
                relname,
                TableInfo(
                    table=relname,
                    kind="view" if relkind in ("v", "m") else "table",
                    columns=[],
                    primary_key=[],
                    foreign_keys=[],
                ),
            )
            if column not in _HIDDEN_COLUMNS:
                info["columns"].append(ColumnInfo(name=column, type=col_type))

        cur = await conn.execute(_CONSTRAINTS_SQL)
        for relname, contype, column, ref_table, ref_column in await cur.fetchall():
            info = tables.get(relname)
            if info is None:
                continue
            if contype == "p":
                info["primary_key"].append(column)
            else:
                info["foreign_keys"].append((column, ref_table, ref_column))

    _tables_cache = tables
    return tables


async def list_tables() -> list[str]:
    """Names of the base tables and views in `public` the read-only user can read."""
    return sorted(await _load_tables())


async def get_table_info() -> list[TableInfo]:
    """Structured schema for every table and view (used by `/api/schema` in B10)."""
    tables = await _load_tables()
    return [tables[name] for name in sorted(tables)]


def _short(value: JSONValue) -> str:
    text = "NULL" if value is None else str(value)
    if len(text) > _SAMPLE_VALUE_MAX_CHARS:
        text = text[: _SAMPLE_VALUE_MAX_CHARS - 3] + "..."
    return text


async def get_table_schema(tables: list[str]) -> str:
    """Compact text for the given tables: columns with types, PK, FKs and 3 sample rows.

    Unknown table names are listed in a note at the end instead of raising.
    """
    known = await _load_tables()
    blocks: list[str] = []
    unknown: list[str] = []

    async with get_pools().dvd.connection() as conn:
        for name in tables:
            info = known.get(name.strip().lower())
            if info is None:
                unknown.append(name)
                continue

            fk_by_col = {col: f"{ref_t}.{ref_c}" for col, ref_t, ref_c in info["foreign_keys"]}
            lines = [f"{info['kind'].upper()} {info['table']}"]
            for col in info["columns"]:
                tags = []
                if col["name"] in info["primary_key"]:
                    tags.append("PK")
                if col["name"] in fk_by_col:
                    tags.append(f"FK->{fk_by_col[col['name']]}")
                suffix = f"  [{', '.join(tags)}]" if tags else ""
                lines.append(f"  {col['name']} {col['type']}{suffix}")

            column_names = [c["name"] for c in info["columns"]]
            query = pgsql.SQL("SELECT {cols} FROM {table} LIMIT {n}").format(
                cols=pgsql.SQL(", ").join(pgsql.Identifier(c) for c in column_names),
                table=pgsql.Identifier(info["table"]),
                n=pgsql.Literal(_SAMPLE_ROWS),
            )
            try:
                cur = await conn.execute(query)
                rows = await cur.fetchall()
                lines.append("  sample rows:")
                lines.append("    " + " | ".join(column_names))
                for row in rows:
                    lines.append("    " + " | ".join(_short(to_json_safe(v)) for v in row))
            except psycopg.Error as exc:
                logger.warning("Sample rows failed for %s: %s", info["table"], exc)
                lines.append("  sample rows: unavailable")
            blocks.append("\n".join(lines))

    if unknown:
        blocks.append(f"Unknown tables (ignored): {', '.join(unknown)}")
    return "\n\n".join(blocks)


async def get_schema_summary() -> str:
    """One line per table/view, e.g. `film(film_id PK, title, ..., language_id FK->language)`.

    Base tables come first, then views. Cached after the first call.
    """
    global _summary_cache
    if _summary_cache is not None:
        return _summary_cache

    tables = await _load_tables()
    table_lines: list[str] = []
    view_lines: list[str] = []
    for name in sorted(tables):
        info = tables[name]
        fk_by_col = {col: ref_t for col, ref_t, _ in info["foreign_keys"]}
        parts = []
        for col in info["columns"]:
            part = col["name"]
            if col["name"] in info["primary_key"]:
                part += " PK"
            if col["name"] in fk_by_col:
                part += f" FK->{fk_by_col[col['name']]}"
            parts.append(part)
        line = f"{name}({', '.join(parts)})"
        (view_lines if info["kind"] == "view" else table_lines).append(line)

    summary = "Tables:\n" + "\n".join(table_lines)
    if view_lines:
        summary += "\n\nViews:\n" + "\n".join(view_lines)
    _summary_cache = summary
    return summary


async def get_data_date_range() -> dict[str, str | None]:
    """Earliest and latest rental and payment dates as ISO strings (cached).

    The data is historical (2005-2007): "last month" means relative to these dates.
    """
    global _date_range_cache
    if _date_range_cache is not None:
        return _date_range_cache

    async with get_pools().dvd.connection() as conn:
        cur = await conn.execute(
            "SELECT (SELECT MIN(rental_date) FROM rental), (SELECT MAX(rental_date) FROM rental),"
            " (SELECT MIN(payment_date) FROM payment), (SELECT MAX(payment_date) FROM payment)"
        )
        row = await cur.fetchone()
    keys = ("rental_min", "rental_max", "payment_min", "payment_max")
    values = row or (None, None, None, None)
    _date_range_cache = {k: to_json_safe(v) for k, v in zip(keys, values, strict=True)}
    return _date_range_cache


async def run_query(sql: str) -> QueryResult:
    """Validate and run one read-only query. Errors come back in `error`, never raised."""
    settings = get_settings()
    guard = validate_sql(sql, settings.sql_row_limit)
    if not guard.ok:
        return QueryResult(columns=[], rows=[], row_count=0, error=guard.error)

    try:
        async with get_pools().dvd.connection() as conn:
            cur = await conn.execute(guard.sql)
            columns = [d.name for d in cur.description or []]
            raw_rows = await cur.fetchmany(settings.sql_row_limit)
    except psycopg.errors.QueryCanceled:
        message = f"Query timed out after {settings.sql_timeout_ms} ms. Simplify it or filter more."
        logger.warning("run_query timeout: %s", guard.sql)
        return QueryResult(columns=[], rows=[], row_count=0, error=message)
    except psycopg.Error as exc:
        diag = exc.diag
        message = (diag.message_primary or str(exc)).strip()
        if diag.message_hint:
            message += f" (hint: {diag.message_hint})"
        logger.info("run_query database error: %s", message)
        return QueryResult(columns=[], rows=[], row_count=0, error=message)
    except Exception as exc:  # pool timeout, network, etc.
        logger.exception("run_query failed")
        return QueryResult(columns=[], rows=[], row_count=0, error=f"{type(exc).__name__}: {exc}")

    rows = [[to_json_safe(v) for v in row] for row in raw_rows]
    return QueryResult(columns=columns, rows=rows, row_count=len(rows), error=None)
