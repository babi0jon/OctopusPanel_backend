from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.queries.listings import list_parse_run_listings
from app.services.g2g.session_manager.profile_info import load_profile_infos as load_g2g_profile_infos
from app.services.z2u.session_manager.profile_info import load_profile_infos as load_z2u_profile_infos


@dataclass(frozen=True)
class ParseRunAssignmentSummary:
    parse_run_id: int
    limit_per_account: int
    total_listings: int
    assigned_listings: int
    unassigned_listings: int
    accounts_available: int
    accounts_used: int


async def assign_parse_run_listings(
    db: AsyncSession,
    *,
    parse_run_id: int,
    limit_per_account: int,
) -> ParseRunAssignmentSummary:
    listings = await list_parse_run_listings(
        db,
        parse_run_id=parse_run_id,
        marketplace=None,
    )
    if not listings:
        raise LookupError(f"No listings were found for parse run {parse_run_id}")

    account_ids = await _load_universal_account_ids()
    if not account_ids:
        raise ValueError("No configured accounts were found. Add at least one account before saving assignments.")

    assigned_count = 0
    synced_at = datetime.now(UTC).replace(tzinfo=None)

    if len(account_ids) == 1:
        assigned_account = account_ids[0]
        for listing in listings:
            listing.assigned_account = assigned_account
            listing.synced_at = synced_at
        assigned_count = len(listings)
    else:
        for index, listing in enumerate(listings):
            account_index = index // limit_per_account
            assigned_account = account_ids[account_index] if account_index < len(account_ids) else ""
            listing.assigned_account = assigned_account
            listing.synced_at = synced_at
            if assigned_account:
                assigned_count += 1

    await db.commit()

    return ParseRunAssignmentSummary(
        parse_run_id=parse_run_id,
        limit_per_account=limit_per_account,
        total_listings=len(listings),
        assigned_listings=assigned_count,
        unassigned_listings=len(listings) - assigned_count,
        accounts_available=len(account_ids),
        accounts_used=min(len(account_ids), 1 if len(account_ids) == 1 and listings else _count_accounts_used(assigned_count, limit_per_account)),
    )


async def _load_universal_account_ids() -> list[str]:
    g2g_profiles, z2u_profiles = await asyncio.gather(
        asyncio.to_thread(load_g2g_profile_infos),
        asyncio.to_thread(load_z2u_profile_infos),
    )

    account_ids: list[str] = []
    seen_ids: set[str] = set()

    for profile in g2g_profiles:
        account_id = str(profile.seller_id or "").strip()
        if not account_id or account_id in seen_ids:
            continue
        seen_ids.add(account_id)
        account_ids.append(account_id)

    for profile in z2u_profiles:
        account_id = str(profile.username or "").strip()
        if not account_id or account_id in seen_ids:
            continue
        seen_ids.add(account_id)
        account_ids.append(account_id)

    return account_ids


def _count_accounts_used(assigned_count: int, limit_per_account: int) -> int:
    if assigned_count <= 0:
        return 0
    return ((assigned_count - 1) // limit_per_account) + 1
