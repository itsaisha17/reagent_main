"""Safe, read-only SQLite access."""
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path

_ALLOWED = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION,
            33}  # 33 = SQLITE_RECURSIVE (WITH RECURSIVE)


@dataclass
class QueryResult:
    status: str  # "success" | "error" | "timeout"
    columns: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    error: str | None = None
    execution_time_ms: float = 0.0
    truncated: bool = False


def _connect(db_path: str) -> sqlite3.Connection:
    path = Path(db_path).resolve()
    if not path.exists():
        raise FileNotFoundError(f"No database at {path}. Run scripts/create_sample_db.py")
    return sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)


def get_schema(db_path: str) -> str:
    """Return the CREATE TABLE statements, which we show to the LLM."""
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type IN ('table','view') "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
        return "\n\n".join(r[0] for r in rows)
    finally:
        conn.close()


def execute_query(db_path: str, sql: str, timeout_s: float = 5.0, max_rows: int = 200) -> QueryResult:
    conn = _connect(db_path)
    # Second safety layer: refuse anything that is not a read.
    conn.set_authorizer(lambda action, *_: sqlite3.SQLITE_OK if action in _ALLOWED else sqlite3.SQLITE_DENY)
    start = time.perf_counter()
    deadline = start + timeout_s
    timed_out = False

    def check_time():
        nonlocal timed_out
        timed_out = time.perf_counter() > deadline
        return 1 if timed_out else 0  # non-zero aborts the query

    conn.set_progress_handler(check_time, 1000)
    elapsed = lambda: round((time.perf_counter() - start) * 1000, 2)
    try:
        cursor = conn.execute(sql)  # sqlite3 rejects multiple statements
        if cursor.description is None:
            return QueryResult("error", error="Not a SELECT query", execution_time_ms=elapsed())
        rows = cursor.fetchmany(max_rows + 1)
        return QueryResult("success", [d[0] for d in cursor.description], rows[:max_rows],
                           execution_time_ms=elapsed(), truncated=len(rows) > max_rows)
    except (sqlite3.Error, sqlite3.Warning) as exc:
        return QueryResult("timeout" if timed_out else "error",
                           error=f"{type(exc).__name__}: {exc}", execution_time_ms=elapsed())
    finally:
        conn.close()


def get_schema_names(db_path: str) -> dict:
    """Return {table: [columns]}; used to suggest close matches for wrong names."""
    conn = _connect(db_path)
    try:
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%'")]
        return {t: [c[1] for c in conn.execute(f'PRAGMA table_info("{t}")')] for t in tables}
    finally:
        conn.close()
