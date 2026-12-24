"""`validate_sql()`: the gate every LLM-written statement passes before it runs.

This is one layer of three. The others are the read-only `cinescope_ro` role (with a
column-level grant hiding `staff.password` / `staff.picture`) and the statement timeout.
The guard gives the SQL Agent clear, fixable error messages before the database is touched.

Rules:
- Exactly one statement, and it must be a query (SELECT, WITH ... SELECT, UNION/INTERSECT/EXCEPT).
- No writes or DDL anywhere in the tree (including data-modifying CTEs), no SELECT ... INTO,
  no row locks (FOR UPDATE).
- No sensitive columns (`staff.password`, `staff.picture`, `film.fulltext`), including through
  `SELECT *` or whole-row references on `staff` / `film`.
- No system catalogs (`pg_catalog`, `information_schema`, `pg_*`): the schema tools cover those.
- No dangerous server functions (`pg_sleep`, file access, `dblink`, ...).
- The outermost query gets `LIMIT row_limit` if it has none, and a larger LIMIT is lowered.
"""

import logging
from dataclasses import dataclass

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

logger = logging.getLogger(__name__)

# sqlglot logs a warning when it falls back to a generic Command; we reject those anyway.
logging.getLogger("sqlglot").setLevel(logging.ERROR)

# Any of these node types anywhere in the tree means the statement is not read-only.
_FORBIDDEN_NODES: tuple[type[exp.Expression], ...] = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Merge,
    exp.Drop,
    exp.Alter,
    exp.Create,
    exp.TruncateTable,
    exp.Copy,
    exp.Command,
    exp.Grant,
    exp.Revoke,
    exp.Set,
    exp.Transaction,
    exp.Commit,
    exp.Into,  # SELECT ... INTO new_table
    exp.Lock,  # FOR UPDATE / FOR SHARE
)

# Column names that must never be read. Only `staff` and `film` have these in dvdrental.
_BLOCKED_COLUMNS: dict[str, str] = {
    "password": "staff.password",
    "picture": "staff.picture",
    "fulltext": "film.fulltext",
}
# Tables containing a blocked column: no `SELECT *` / `t.*` / whole-row `t` on these.
_SENSITIVE_TABLES = frozenset({"staff", "film"})

_BLOCKED_SCHEMAS = frozenset({"pg_catalog", "information_schema", "pg_toast"})

_BLOCKED_FUNCTIONS = frozenset(
    {
        "pg_sleep",
        "pg_sleep_for",
        "pg_sleep_until",
        "pg_read_file",
        "pg_read_binary_file",
        "pg_ls_dir",
        "pg_stat_file",
        "lo_import",
        "lo_export",
        "lo_get",
        "dblink",
        "dblink_exec",
        "set_config",
        "current_setting",
        "pg_terminate_backend",
        "pg_cancel_backend",
        "pg_reload_conf",
        "pg_advisory_lock",
        "pg_advisory_xact_lock",
        "query_to_xml",
        "query_to_xml_and_xmlschema",
        "txid_current",
    }
)


@dataclass(frozen=True)
class GuardResult:
    ok: bool
    sql: str  # the SQL to run (LIMIT added/lowered); the input SQL when ok is False
    error: str | None = None


def _fail(sql: str, error: str) -> GuardResult:
    logger.info("SQL rejected: %s", error)
    return GuardResult(ok=False, sql=sql, error=error)


def _function_name(node: exp.Func) -> str:
    if isinstance(node, exp.Anonymous):
        return str(node.name).lower()
    return node.sql_name().lower()


def _check_sensitive_stars(tree: exp.Expression) -> str | None:
    """Reject `SELECT *`, `alias.*` and whole-row `alias` that would expose a blocked column."""
    for select in tree.find_all(exp.Select):
        # Aliases (or names) of staff/film tables in this SELECT's own FROM/JOINs.
        sensitive: set[str] = set()
        # The FROM arg is "from_" in recent sqlglot and "from" in older versions.
        from_clause = select.args.get("from_") or select.args.get("from")
        for source in [from_clause, *(select.args.get("joins") or [])]:
            if source is None:
                continue
            table = source.this
            if isinstance(table, exp.Table) and table.name.lower() in _SENSITIVE_TABLES:
                sensitive.add(table.alias_or_name.lower())
        if not sensitive:
            continue

        for projection in select.expressions:
            item = projection.unalias() if isinstance(projection, exp.Alias) else projection
            if isinstance(item, exp.Star):
                return (
                    "SELECT * is not allowed on staff or film (they contain blocked columns). "
                    "List the columns you need."
                )
            if isinstance(item, exp.Column) and isinstance(item.this, exp.Star):
                if item.table.lower() in sensitive:
                    return (
                        f"{item.table}.* is not allowed on staff or film. "
                        "List the columns you need."
                    )

        # Whole-row references such as `SELECT f FROM film f` or `row_to_json(s)`.
        for column in select.find_all(exp.Column):
            if not column.table and column.name.lower() in sensitive:
                return (
                    f"Whole-row reference '{column.name}' is not allowed on staff or film. "
                    "List the columns you need."
                )
    return None


def _apply_limit(tree: exp.Query, row_limit: int) -> bool:
    """Add or lower the outermost LIMIT. Returns True if the tree changed."""
    current = tree.args.get("limit")
    if isinstance(current, exp.Limit):
        value = current.expression
        if isinstance(value, exp.Literal) and value.is_int and int(value.this) <= row_limit:
            return False
    elif isinstance(current, exp.Fetch):
        count = current.args.get("count")
        if isinstance(count, exp.Literal) and count.is_int and int(count.this) <= row_limit:
            return False
    tree.set("limit", exp.Limit(expression=exp.Literal.number(row_limit)))
    return True


def validate_sql(sql: str, row_limit: int) -> GuardResult:
    """Check that `sql` is a single safe read-only query and enforce the row limit."""
    original = (sql or "").strip()
    if not original:
        return _fail(original, "Empty SQL.")

    try:
        statements = [s for s in sqlglot.parse(original, read="postgres") if s is not None]
    except ParseError as exc:
        first_error = str(exc).splitlines()[0]
        return _fail(original, f"SQL could not be parsed: {first_error}")

    if len(statements) != 1:
        return _fail(original, f"Exactly one statement is allowed, got {len(statements)}.")
    tree = statements[0]

    if not isinstance(tree, (exp.Select, exp.SetOperation)):
        kind = type(tree).__name__.upper()
        return _fail(original, f"Only SELECT queries are allowed, got {kind}.")

    for node in tree.walk():
        if isinstance(node, _FORBIDDEN_NODES):
            kind = type(node).__name__.upper()
            return _fail(original, f"Only read-only SELECT queries are allowed ({kind} found).")

    for column in tree.find_all(exp.Column):
        blocked = _BLOCKED_COLUMNS.get(column.name.lower())
        if blocked:
            return _fail(original, f"Column {blocked} must never be selected.")

    star_error = _check_sensitive_stars(tree)
    if star_error:
        return _fail(original, star_error)

    for table in tree.find_all(exp.Table):
        schema = table.db.lower()
        name = table.name.lower()
        if schema in _BLOCKED_SCHEMAS or name.startswith("pg_"):
            return _fail(
                original,
                f"System catalog '{table.sql(dialect='postgres')}' is not allowed. "
                "Query the dvdrental tables in the public schema.",
            )

    for func in tree.find_all(exp.Func):
        name = _function_name(func)
        if name in _BLOCKED_FUNCTIONS:
            return _fail(original, f"Function {name}() is not allowed.")

    text = original.rstrip().rstrip(";").rstrip()
    had_limit = tree.args.get("limit") is not None
    if not _apply_limit(tree, row_limit):
        # Nothing changed: run the original text, so sqlglot can't alter its meaning.
        return GuardResult(ok=True, sql=text)

    if not had_limit:
        # Keep the author's formatting: append LIMIT on a new line (so a trailing `--` comment
        # can't swallow it), then confirm it parses as the outermost LIMIT.
        appended = f"{text}\nLIMIT {row_limit}"
        if _outer_limit_is(appended, row_limit):
            return GuardResult(ok=True, sql=appended)
    # An existing LIMIT had to be lowered (or appending didn't parse): use sqlglot's rewrite.
    return GuardResult(ok=True, sql=tree.sql(dialect="postgres"))


def _outer_limit_is(sql: str, row_limit: int) -> bool:
    try:
        tree = sqlglot.parse_one(sql, read="postgres")
    except ParseError:
        return False
    limit = tree.args.get("limit")
    return (
        isinstance(limit, exp.Limit)
        and isinstance(limit.expression, exp.Literal)
        and limit.expression.is_int
        and int(limit.expression.this) == row_limit
    )
