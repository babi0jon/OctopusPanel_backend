"""Async SQLite database engine and session factory."""
from __future__ import annotations

from typing import Any, AsyncGenerator

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import get_settings
from app.paths import ensure_sqlite_parent_dir

DATABASE_URL = get_settings().database_url

ensure_sqlite_parent_dir(DATABASE_URL, env_name="DATABASE_URL")

engine = create_async_engine(
    DATABASE_URL,
    echo=False,           # Set True temporarily to debug SQL
)


@event.listens_for(engine.sync_engine, "connect")
def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()

async_session_maker = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,  # Keep objects usable after commit without re-query
)


class Base(DeclarativeBase):
    """Base class for all ORM models."""
    pass


async def create_all_tables() -> None:
    """Create all tables that don't exist yet. Safe to call on every startup."""
    async with engine.begin() as conn:
        await conn.run_sync(_migrate_sqlite_schema)
        await conn.run_sync(Base.metadata.create_all)


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency: yields a database session per request."""
    async with async_session_maker() as session:
        yield session


def _migrate_sqlite_schema(sync_conn) -> None:
    if sync_conn.dialect.name != "sqlite":
        return

    if _table_exists(sync_conn, "parsed_item_ids"):
        sync_conn.exec_driver_sql("DROP TABLE parsed_item_ids")

    if not _table_exists(sync_conn, "listings"):
        return

    _assert_supported_listings_schema(sync_conn, allow_legacy_columns=True)
    _assert_no_orphan_listings(sync_conn)
    if _needs_persistent_listings_migration(sync_conn):
        _migrate_listings_to_persistent_current_state(sync_conn)

    _assert_strict_listings_schema(sync_conn)
    _assert_parse_run_listings_schema(sync_conn)
    _ensure_listings_indexes(sync_conn)
    _ensure_parse_run_listings_indexes(sync_conn)


def _table_exists(sync_conn, table_name: str) -> bool:
    query = "SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?"
    return sync_conn.exec_driver_sql(query, (table_name,)).first() is not None


def _load_column_names(sync_conn, table_name: str) -> set[str]:
    rows = sync_conn.exec_driver_sql(f"PRAGMA table_info({table_name})").mappings().all()
    return {str(row.get("name") or "").strip() for row in rows if str(row.get("name") or "").strip()}


def _assert_supported_listings_schema(sync_conn, *, allow_legacy_columns: bool = False) -> None:
    column_names = _load_column_names(sync_conn, "listings")
    required_columns = {
        "id",
        "parse_run_id",
        "source_item_id",
        "url",
        "title",
        "description",
        "price",
        "assigned_account",
        "marketplace_price",
        "marketplace_category",
        "status",
        "created_at",
        "synced_at",
    }
    missing_columns = sorted(required_columns - column_names)
    unexpected_legacy_columns = _load_legacy_listing_columns(column_names)
    if allow_legacy_columns:
        unexpected_legacy_columns = []
    if missing_columns or unexpected_legacy_columns:
        raise RuntimeError(_build_database_rebuild_message(missing_columns, unexpected_legacy_columns))

    column_rows = sync_conn.exec_driver_sql("PRAGMA table_info(listings)").mappings().all()
    parse_run_row = next(
        (row for row in column_rows if str(row.get("name") or "").strip() == "parse_run_id"),
        None,
    )
    if parse_run_row is None or int(parse_run_row.get("notnull") or 0) != 1:
        raise RuntimeError(
            "Detected incompatible listings schema: listings.parse_run_id must be NOT NULL. "
            "Delete data/octopus.db and restart the API to rebuild the persistent listings database."
        )


def _assert_strict_listings_schema(sync_conn) -> None:
    _assert_supported_listings_schema(sync_conn)

    if not _has_unique_source_item_constraint(sync_conn):
        raise RuntimeError(
            "Detected incompatible listings schema: listings.source_item_id must be unique. "
            "Delete data/octopus.db and restart the API to rebuild the persistent listings database."
        )


def _needs_persistent_listings_migration(sync_conn) -> bool:
    if not _table_exists(sync_conn, "parse_run_listings"):
        return True
    if _load_legacy_listing_columns(_load_column_names(sync_conn, "listings")):
        return True
    return not _has_unique_source_item_constraint(sync_conn)


def _has_unique_source_item_constraint(sync_conn) -> bool:
    index_rows = sync_conn.exec_driver_sql("PRAGMA index_list(listings)").mappings().all()
    for row in index_rows:
        if int(row.get("unique") or 0) != 1:
            continue
        index_name = str(row.get("name") or "").strip()
        if not index_name:
            continue
        index_columns = [
            str(index_column.get("name") or "").strip()
            for index_column in sync_conn.exec_driver_sql(f"PRAGMA index_info({index_name})").mappings().all()
        ]
        if index_columns == ["source_item_id"]:
            return True
    return False


def _migrate_listings_to_persistent_current_state(sync_conn) -> None:
    legacy_rows = sync_conn.exec_driver_sql(
        """
        SELECT *
        FROM listings
        ORDER BY COALESCE(synced_at, created_at) DESC, parse_run_id DESC, id DESC
        """
    ).mappings().all()

    canonical_rows_by_source_item_id: dict[str, dict[str, Any]] = {}
    parse_run_pairs: set[tuple[int, str]] = set()
    for row in legacy_rows:
        parse_run_id = row.get("parse_run_id")
        if parse_run_id is None:
            raise RuntimeError(
                "Detected orphan listings without parse_run_id. Delete data/octopus.db and restart the API to rebuild "
                "the persistent listings database."
            )

        source_item_id = str(row.get("source_item_id") or "").strip()
        if not source_item_id:
            raise RuntimeError(
                "Detected listings without source_item_id. Delete data/octopus.db and restart the API to rebuild "
                "the persistent listings database."
            )

        parse_run_pairs.add((int(parse_run_id), source_item_id))
        if source_item_id in canonical_rows_by_source_item_id:
            continue

        marketplace_category = row.get("marketplace_category")
        if marketplace_category is None:
            raise RuntimeError(
                "Detected listings without marketplace_category. Delete data/octopus.db and restart the API to "
                "rebuild the persistent listings database."
            )

        canonical_rows_by_source_item_id[source_item_id] = {
            "id": int(row["id"]),
            "parse_run_id": int(parse_run_id),
            "source_item_id": source_item_id,
            "url": str(row.get("url") or "").strip(),
            "title": str(row.get("title") or "").strip(),
            "description": str(row.get("description") or "").strip(),
            "price": str(row.get("price") or "").strip(),
            "assigned_account": str(row.get("assigned_account") or "").strip(),
            "marketplace_price": str(row.get("marketplace_price") or row.get("g2g_price") or "").strip(),
            "marketplace_category": str(marketplace_category),
            "status": str(row.get("status") or "parsed").strip().lower() or "parsed",
            "created_at": row.get("created_at"),
            "synced_at": row.get("synced_at") or row.get("created_at"),
        }

    if _table_exists(sync_conn, "parse_run_listings"):
        sync_conn.exec_driver_sql("DROP TABLE parse_run_listings")

    sync_conn.exec_driver_sql("ALTER TABLE listings RENAME TO listings_legacy")
    sync_conn.exec_driver_sql(
        """
        CREATE TABLE listings (
            id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
            parse_run_id INTEGER NOT NULL REFERENCES parse_runs (id),
            source_item_id VARCHAR(64) NOT NULL,
            url VARCHAR(2048) NOT NULL DEFAULT '',
            title VARCHAR(512) NOT NULL DEFAULT '',
            description TEXT NOT NULL DEFAULT '',
            price VARCHAR(64) NOT NULL DEFAULT '',
            assigned_account VARCHAR(256) NOT NULL DEFAULT '',
            marketplace_price VARCHAR(64) NOT NULL DEFAULT '',
            marketplace_category VARCHAR(128) NOT NULL DEFAULT '',
            status VARCHAR(7) NOT NULL DEFAULT 'parsed',
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            synced_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            CONSTRAINT uq_listings_source_item UNIQUE (source_item_id)
        )
        """
    )
    sync_conn.exec_driver_sql(
        """
        CREATE TABLE parse_run_listings (
            parse_run_id INTEGER NOT NULL REFERENCES parse_runs (id) ON DELETE CASCADE,
            listing_id INTEGER NOT NULL REFERENCES listings (id) ON DELETE CASCADE,
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (parse_run_id, listing_id)
        )
        """
    )

    for row in canonical_rows_by_source_item_id.values():
        sync_conn.exec_driver_sql(
            """
            INSERT INTO listings (
                id,
                parse_run_id,
                source_item_id,
                url,
                title,
                description,
                price,
                assigned_account,
                marketplace_price,
                marketplace_category,
                status,
                created_at,
                synced_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                row["id"],
                row["parse_run_id"],
                row["source_item_id"],
                row["url"],
                row["title"],
                row["description"],
                row["price"],
                row["assigned_account"],
                row["marketplace_price"],
                row["marketplace_category"],
                row["status"],
                row["created_at"],
                row["synced_at"],
            ),
        )

    for parse_run_id, source_item_id in sorted(parse_run_pairs):
        listing_id = int(canonical_rows_by_source_item_id[source_item_id]["id"])
        sync_conn.exec_driver_sql(
            "INSERT INTO parse_run_listings (parse_run_id, listing_id) VALUES (?, ?)",
            (parse_run_id, listing_id),
        )

    _ensure_listings_indexes(sync_conn)
    _ensure_parse_run_listings_indexes(sync_conn)
    sync_conn.exec_driver_sql("DROP TABLE listings_legacy")


def _assert_parse_run_listings_schema(sync_conn) -> None:
    if not _table_exists(sync_conn, "parse_run_listings"):
        raise RuntimeError(
            "Detected incompatible database schema: parse_run_listings table is missing. "
            "Delete data/octopus.db and restart the API to rebuild the persistent listings database."
        )

    column_names = _load_column_names(sync_conn, "parse_run_listings")
    required_columns = {"parse_run_id", "listing_id", "created_at"}
    missing_columns = sorted(required_columns - column_names)
    if missing_columns:
        raise RuntimeError(
            "Detected incompatible parse_run_listings schema "
            f"(missing columns: {', '.join(missing_columns)}). Delete data/octopus.db and restart the API to rebuild the database."
        )


def _assert_no_orphan_listings(sync_conn) -> None:
    orphan_count = int(
        sync_conn.exec_driver_sql("SELECT COUNT(*) FROM listings WHERE parse_run_id IS NULL").scalar_one()
    )
    if orphan_count:
        raise RuntimeError(
            "Detected orphan listings without parse_run_id. Delete data/octopus.db and restart the API to rebuild "
            "the persistent listings database."
        )


def _ensure_listings_indexes(sync_conn) -> None:
    sync_conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_listings_source_item_id ON listings (source_item_id)")
    sync_conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_listings_parse_run_id ON listings (parse_run_id)")
    sync_conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_listings_status ON listings (status)")
    sync_conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_listings_assigned_account ON listings (assigned_account)")


def _ensure_parse_run_listings_indexes(sync_conn) -> None:
    sync_conn.exec_driver_sql(
        "CREATE INDEX IF NOT EXISTS ix_parse_run_listings_listing_id ON parse_run_listings (listing_id)"
    )


def _build_database_rebuild_message(
    missing_columns: list[str],
    unexpected_legacy_columns: list[str],
) -> str:
    details: list[str] = []
    if missing_columns:
        details.append(f"missing columns: {', '.join(missing_columns)}")
    if unexpected_legacy_columns:
        details.append(f"legacy columns present: {', '.join(unexpected_legacy_columns)}")
    detail_text = "; ".join(details) if details else "schema mismatch detected"
    return (
        "Detected incompatible listings schema for persistent current-state listings "
        f"({detail_text}). Delete data/octopus.db and restart the API to rebuild the database."
    )


def _load_legacy_listing_columns(column_names: set[str]) -> list[str]:
    legacy_columns = {
        legacy_column
        for legacy_column in ("updated_at", "item_id", "g2g_price", "g2g_category", "marketplace")
        if legacy_column in column_names
    }
    legacy_columns.update(
        column_name
        for column_name in column_names
        if column_name.startswith("minecraft_")
    )
    return sorted(legacy_columns)
