"""SQLite Explorer MCP Server.

Exposes tools to explore SQLite databases: list databases, tables,
schemas, statistics, and run read-only queries.

Run standalone:
    python -m mcp_servers.sqlite_explorer

Or connect from the agent backend (see app/tools/mcp_client.py).
"""

import sqlite3
from pathlib import Path
from typing import Any

from fastmcp import FastMCP

mcp = FastMCP("sqlite-explorer")

# Default directory to look for databases (backend/data/)
DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"

# Maximum rows returned by queries
MAX_ROWS = 500


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _search_dirs() -> list[Path]:
    """Directories whose databases may be opened, in priority order.

    The current request's workspace (via ContextVar) and the app's data
    directory: nothing else on disk is reachable.
    """
    from app.tools.workspace import get_workspace

    workspace = get_workspace()
    dirs = [workspace] if workspace.is_dir() else []
    dirs.append(DEFAULT_DATA_DIR)
    return dirs


def _is_allowed(path: Path) -> bool:
    resolved = path.resolve()
    return any(resolved.is_relative_to(d.resolve()) for d in _search_dirs())


def _resolve_db(database: str) -> Path:
    """Find a database by filename or path inside the allowed directories."""
    search_dirs = _search_dirs()
    for name in (database, f"{database}.db"):
        for base in search_dirs:
            candidate = base / name  # an absolute name replaces the base
            if candidate.is_file() and _is_allowed(candidate):
                return candidate.resolve()

    searched = ", ".join(str(d) for d in search_dirs)
    raise FileNotFoundError(f"Database not found: {database} (allowed: {searched})")


def _connect_readonly(path: Path) -> sqlite3.Connection:
    """Open a SQLite connection in read-only mode."""
    # as_uri() escapes '?' and '#', which would otherwise change the mode
    conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _serialize_value(value: Any) -> Any:
    """Convert SQLite values to JSON-serializable types."""
    if isinstance(value, bytes):
        return f"<blob {len(value)} bytes>"
    return value


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------

@mcp.tool
def list_databases(directory: str = "") -> list[dict]:
    """List SQLite database files available for exploration.

    By default, scans the current workspace and the app's data directory.

    Args:
        directory: Directory to scan instead (optional).
    """
    if directory:
        requested = Path(directory).expanduser()
        if not _is_allowed(requested):
            raise ValueError(f"Directory not allowed: {directory}")
        search_dirs = [requested]
    else:
        search_dirs = _search_dirs()

    databases = []
    seen: set[str] = set()
    for search_dir in search_dirs:
        if not search_dir.exists():
            continue
        for pattern in ("*.db", "*.sqlite", "*.sqlite3"):
            for path in search_dir.glob(pattern):
                if str(path) in seen or not _is_allowed(path):
                    continue
                seen.add(str(path))
                databases.append({
                    "name": path.name,
                    "path": str(path),
                    "size_bytes": path.stat().st_size,
                    "size_human": _human_size(path.stat().st_size),
                })
    return databases


@mcp.tool
def database_info(database: str) -> dict:
    """Get an overview of a SQLite database: size, tables, total rows.

    Args:
        database: Database filename or path (e.g. 'diy_agent.db').
    """
    path = _resolve_db(database)
    conn = _connect_readonly(path)
    try:
        tables = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        ).fetchall()

        table_names = [t["name"] for t in tables]
        total_rows = 0
        tables_detail = []
        for name in table_names:
            count = conn.execute(f'SELECT COUNT(*) AS c FROM "{name}"').fetchone()["c"]
            total_rows += count
            tables_detail.append({"name": name, "rows": count})

        return {
            "database": path.name,
            "path": str(path),
            "size_bytes": path.stat().st_size,
            "size_human": _human_size(path.stat().st_size),
            "table_count": len(table_names),
            "total_rows": total_rows,
            "tables": tables_detail,
        }
    finally:
        conn.close()


@mcp.tool
def list_tables(database: str) -> list[dict]:
    """List all tables in a database with their row counts.

    Args:
        database: Database filename or path.
    """
    path = _resolve_db(database)
    conn = _connect_readonly(path)
    try:
        rows = conn.execute(
            "SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()

        tables = []
        for row in rows:
            count = conn.execute(
                f'SELECT COUNT(*) AS c FROM "{row["name"]}"'
            ).fetchone()["c"]
            tables.append({
                "name": row["name"],
                "rows": count,
                "sql": row["sql"],
            })
        return tables
    finally:
        conn.close()


@mcp.tool
def describe_table(database: str, table: str) -> dict:
    """Get the full schema of a table: columns, types, primary keys, indexes, foreign keys.

    Args:
        database: Database filename or path.
        table: Table name.
    """
    path = _resolve_db(database)
    conn = _connect_readonly(path)
    try:
        # Columns
        columns = [
            {
                "name": col["name"],
                "type": col["type"],
                "nullable": not col["notnull"],
                "default": col["dflt_value"],
                "primary_key": bool(col["pk"]),
            }
            for col in conn.execute(f'PRAGMA table_info("{table}")').fetchall()
        ]
        if not columns:
            raise ValueError(f"Table not found: {table}")

        # Indexes
        indexes = [
            {"name": idx["name"], "unique": bool(idx["unique"])}
            for idx in conn.execute(f'PRAGMA index_list("{table}")').fetchall()
        ]

        # Foreign keys
        foreign_keys = [
            {
                "column": fk["from"],
                "references_table": fk["table"],
                "references_column": fk["to"],
            }
            for fk in conn.execute(f'PRAGMA foreign_key_list("{table}")').fetchall()
        ]

        # Row count
        count = conn.execute(f'SELECT COUNT(*) AS c FROM "{table}"').fetchone()["c"]

        # CREATE statement
        sql_row = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name = ?",
            (table,),
        ).fetchone()

        return {
            "table": table,
            "rows": count,
            "columns": columns,
            "indexes": indexes,
            "foreign_keys": foreign_keys,
            "sql": sql_row["sql"] if sql_row else None,
        }
    finally:
        conn.close()


@mcp.tool
def sample_rows(database: str, table: str, limit: int = 5) -> list[dict]:
    """Get a sample of rows from a table to see what the data looks like.

    Args:
        database: Database filename or path.
        table: Table name.
        limit: Number of rows to return (max 50).
    """
    path = _resolve_db(database)
    limit = min(max(1, limit), 50)
    conn = _connect_readonly(path)
    try:
        rows = conn.execute(
            f'SELECT * FROM "{table}" LIMIT {limit}'
        ).fetchall()
        return [
            {key: _serialize_value(row[key]) for key in row.keys()}
            for row in rows
        ]
    finally:
        conn.close()


@mcp.tool
def query(database: str, sql: str) -> dict:
    """Run a read-only SQL query (SELECT only) against a database.

    Args:
        database: Database filename or path.
        sql: A SELECT query. Only read-only statements are allowed.
    """
    stripped = sql.strip().rstrip(";").lower()
    if not stripped.startswith("select") and not stripped.startswith("with"):
        raise ValueError("Only SELECT queries are allowed (read-only mode)")

    path = _resolve_db(database)
    conn = _connect_readonly(path)
    try:
        # Only append LIMIT if the query doesn't already have one
        cleaned = sql.rstrip().rstrip(";")
        has_limit = "limit" in stripped.split()
        effective_sql = cleaned if has_limit else f"{cleaned} LIMIT {MAX_ROWS}"

        cursor = conn.execute(effective_sql)
        rows = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description] if cursor.description else []
        return {
            "columns": columns,
            "rows": [
                {col: _serialize_value(row[col]) for col in columns}
                for row in rows
            ],
            "row_count": len(rows),
            "truncated": not has_limit and len(rows) >= MAX_ROWS,
        }
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Utils
# ---------------------------------------------------------------------------

def _human_size(size: int) -> str:
    """Format bytes as human-readable size."""
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


if __name__ == "__main__":
    mcp.run()
