from __future__ import annotations

import sqlite3
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"

OCTOPUS_DB = DATA_DIR / "octopus.db"
PARSE_SOURCES_DB = DATA_DIR / "parse_sources.db"


def has_table(conn: sqlite3.Connection, table_name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (table_name,),
    ).fetchone()
    return row is not None


def reset_sequence(conn: sqlite3.Connection, table_names: list[str]) -> None:
    if not has_table(conn, "sqlite_sequence"):
        return
    conn.executemany(
        "DELETE FROM sqlite_sequence WHERE name = ?",
        [(table_name,) for table_name in table_names],
    )


def cleanup_octopus_db() -> None:
    if not OCTOPUS_DB.exists():
        raise FileNotFoundError(f"Database not found: {OCTOPUS_DB}")

    with sqlite3.connect(OCTOPUS_DB) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        for table_name in (
            "parse_run_listings",
            "listings",
            "parse_runs",
            "job_logs",
            "z2u_cleanup_settings",
        ):
            if has_table(conn, table_name):
                conn.execute(f"DELETE FROM {table_name}")
        reset_sequence(conn, ["parse_runs", "listings", "job_logs", "z2u_cleanup_settings"])


def cleanup_parse_sources_db() -> None:
    if not PARSE_SOURCES_DB.exists():
        raise FileNotFoundError(f"Database not found: {PARSE_SOURCES_DB}")

    with sqlite3.connect(PARSE_SOURCES_DB) as conn:
        if has_table(conn, "parse_sources"):
            conn.execute("DELETE FROM parse_sources")
        reset_sequence(conn, ["parse_sources"])


def main() -> int:
    cleanup_octopus_db()
    cleanup_parse_sources_db()
    print("Database cleanup complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
