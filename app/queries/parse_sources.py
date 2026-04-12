from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from sqlalchemy import delete, func, select

from app.schemas.parse_sources import ParseSourceImportRow
from app.services.lolz.scrapers.scraper_registry import detect_platform
from app.sources_database import async_session_maker
from app.sources_models import ParseSource


class ParseSourceConflictError(ValueError):
    pass


class ParseSourceNotFoundError(ValueError):
    pass


@dataclass(frozen=True)
class ParseSourceSnapshot:
    link: str
    markup: float


async def list_parse_sources(*, platform: str | None, enabled: bool | None) -> list[ParseSource]:
    async with async_session_maker() as session:
        statement = select(ParseSource).order_by(ParseSource.platform.asc(), ParseSource.link.asc())
        if platform is not None:
            statement = statement.where(ParseSource.platform == str(platform).strip().lower())
        if enabled is not None:
            statement = statement.where(ParseSource.enabled == enabled)
        return list((await session.execute(statement)).scalars().all())


async def create_parse_source(*, link: str, notes: str, markup: float, enabled: bool) -> ParseSource:
    raw_link = str(link).strip()
    if not raw_link:
        raise ValueError("Link is required")

    async with async_session_maker() as session:
        existing = await session.get(ParseSource, raw_link)
        if existing is not None:
            raise ParseSourceConflictError(f"Link already exists: {raw_link}")

        source = ParseSource(
            link=raw_link,
            platform=detect_platform(raw_link),
            notes=str(notes or "").strip(),
            markup=float(markup),
            enabled=bool(enabled),
        )
        session.add(source)
        await session.commit()
        await session.refresh(source)
        return source


async def update_parse_source(
    *,
    current_link: str,
    link: str | None,
    notes: str | None,
    markup: float | None,
    enabled: bool | None,
) -> ParseSource:
    lookup_link = str(current_link).strip()
    if not lookup_link:
        raise ValueError("current_link is required")

    async with async_session_maker() as session:
        source = await session.get(ParseSource, lookup_link)
        if source is None:
            raise ParseSourceNotFoundError(f"Link not found: {lookup_link}")

        if link is not None:
            next_link = str(link).strip()
            if not next_link:
                raise ValueError("link cannot be empty")
            if next_link != source.link:
                link_conflict = await session.get(ParseSource, next_link)
                if link_conflict is not None:
                    raise ParseSourceConflictError(f"Link already exists: {next_link}")
                source.link = next_link
            source.platform = detect_platform(source.link)

        if notes is not None:
            source.notes = str(notes).strip()
        if markup is not None:
            source.markup = float(markup)
        if enabled is not None:
            source.enabled = bool(enabled)

        await session.commit()
        await session.refresh(source)
        return source


async def delete_parse_source(*, link: str) -> None:
    raw_link = str(link).strip()
    if not raw_link:
        raise ValueError("Link is required")

    async with async_session_maker() as session:
        source = await session.get(ParseSource, raw_link)
        if source is None:
            raise ParseSourceNotFoundError(f"Link not found: {raw_link}")
        await session.delete(source)
        await session.commit()


async def import_parse_sources_rows(rows: Iterable[ParseSourceImportRow]) -> int:
    parsed_rows = list(rows)
    if not parsed_rows:
        raise ValueError("Import file is empty")

    seen_links: set[str] = set()
    normalized_rows: list[ParseSourceImportRow] = []
    for row in parsed_rows:
        link = str(row.link).strip()
        if not link:
            raise ValueError("Link is required")
        if link in seen_links:
            raise ParseSourceConflictError(f"Duplicate link in uploaded file: {link}")
        seen_links.add(link)
        normalized_rows.append(ParseSourceImportRow(link=link, markup=float(row.markup), notes=row.notes))

    async with async_session_maker() as session:
        existing_links = {
            str(link).strip()
            for link in (await session.execute(select(ParseSource.link))).scalars().all()
        }
        duplicate_links = sorted(link for link in seen_links if link in existing_links)
        if duplicate_links:
            raise ParseSourceConflictError(f"Link already exists: {duplicate_links[0]}")

        for row in normalized_rows:
            session.add(
                ParseSource(
                    link=row.link,
                    platform=detect_platform(row.link),
                    notes=str(row.notes or "").strip(),
                    markup=float(row.markup),
                    enabled=True,
                )
            )

        await session.commit()
        return len(normalized_rows)


async def load_enabled_parse_sources_snapshot(
    *,
    selected_categories: list[str] | None = None,
) -> list[ParseSourceSnapshot]:
    async with async_session_maker() as session:
        statement = (
            select(ParseSource.link, ParseSource.markup)
            .where(ParseSource.enabled.is_(True))
            .order_by(ParseSource.link.asc())
        )
        if selected_categories is not None:
            statement = statement.where(ParseSource.platform.in_(selected_categories))
        rows = (await session.execute(statement)).all()
        return [ParseSourceSnapshot(link=str(link), markup=float(markup)) for link, markup in rows]


async def count_enabled_parse_sources(
    *,
    selected_categories: list[str] | None = None,
) -> int:
    async with async_session_maker() as session:
        statement = select(func.count()).select_from(ParseSource).where(ParseSource.enabled.is_(True))
        if selected_categories is not None:
            statement = statement.where(ParseSource.platform.in_(selected_categories))
        return int((await session.execute(statement)).scalar_one())


async def delete_all_parse_sources() -> int:
    async with async_session_maker() as session:
        result = await session.execute(delete(ParseSource))
        await session.commit()
        row_count = getattr(result, "rowcount", None)
        return int(row_count or 0)
