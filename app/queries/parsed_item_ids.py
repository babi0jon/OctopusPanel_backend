from __future__ import annotations

from sqlalchemy import select

from app.database import async_session_maker
from app.models import Listing


async def load_existing_item_ids() -> set[str]:
    async with async_session_maker() as session:
        statement = select(Listing.source_item_id)
        rows = (await session.execute(statement)).scalars().all()
    return {str(row).strip() for row in rows if str(row).strip()}
