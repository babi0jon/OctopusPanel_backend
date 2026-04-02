"""
SQLAlchemy ORM models.

Replaces:
  - parsed export files →  ParseRun + Listing + ParseRunListing
  - ap_base.txt        →  Listing.source_item_id dedup
  - data/profile-info.txt  →  runtime cleanup profile source (still file-backed)
  - (new)              →  JobLog
"""
from __future__ import annotations

import enum
from datetime import datetime

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class ListingStatus(str, enum.Enum):
    parsed = "parsed"        # just scraped from LOLZ
    posted = "posted"        # successfully posted on target marketplace
    failed = "failed"        # posting failed


class JobStatus(str, enum.Enum):
    queued = "queued"
    in_progress = "in_progress"
    complete = "complete"
    failed = "failed"


# ---------------------------------------------------------------------------
# ParseRun — one parse job execution
# ---------------------------------------------------------------------------

class ParseRun(Base):
    __tablename__ = "parse_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    total_items: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    new_items: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Store the raw links file content so runs are reproducible
    links_file_content: Mapped[str | None] = mapped_column(Text, nullable=True)

    def __repr__(self) -> str:
        return f"<ParseRun id={self.id} new_items={self.new_items}>"


# ---------------------------------------------------------------------------
# Listing — persistent current-state row for one scraped account
# ---------------------------------------------------------------------------

class Listing(Base):
    __tablename__ = "listings"
    __table_args__ = (
        UniqueConstraint("source_item_id", name="uq_listings_source_item"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    parse_run_id: Mapped[int] = mapped_column(ForeignKey("parse_runs.id"), nullable=False, index=True)
    source_item_id: Mapped[str] = mapped_column(String(64), nullable=False, default="", index=True)
    url: Mapped[str] = mapped_column(String(2048), nullable=False, default="")
    title: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    price: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    assigned_account: Mapped[str] = mapped_column(String(256), nullable=False, default="", index=True)
    marketplace_price: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    marketplace_category: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    status: Mapped[ListingStatus] = mapped_column(
        Enum(ListingStatus), nullable=False, default=ListingStatus.parsed, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    synced_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )

    def __repr__(self) -> str:
        return (
            f"<Listing parse_run_id={self.parse_run_id!r} source_item_id={self.source_item_id!r} "
            f"assigned_account={self.assigned_account!r} status={self.status} "
            f"category={self.marketplace_category!r}>"
        )


# ParseRunListing — maps one parse run to stable listing ids
class ParseRunListing(Base):
    __tablename__ = "parse_run_listings"

    parse_run_id: Mapped[int] = mapped_column(ForeignKey("parse_runs.id", ondelete="CASCADE"), primary_key=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("listings.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )


# ---------------------------------------------------------------------------
# JobLog — ARQ job bookkeeping
# ---------------------------------------------------------------------------

class JobLog(Base):
    __tablename__ = "job_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    job_type: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[JobStatus] = mapped_column(
        Enum(JobStatus), nullable=False, default=JobStatus.queued, index=True
    )
    result_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    def __repr__(self) -> str:
        return f"<JobLog job_id={self.job_id!r} status={self.status}>"
