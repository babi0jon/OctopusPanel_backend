from __future__ import annotations

from dataclasses import dataclass
import re

from app.services.g2g.posters.minecraft.constants import SERVER_DATASET_IDS
from app.services.g2g.types import G2GListingData


@dataclass(frozen=True)
class MinecraftOfferSelections:
    version: str
    server: str
    rank: str
    cape: str


_EDITION_RE = re.compile(r"(?im)^\s*Edition\s*:\s*(.+?)\s*$")
_SERVER_RE = re.compile(r"(?im)^\s*Server\s*:\s*(.+?)\s*$")
_RANK_RE = re.compile(r"(?im)^\s*Rank\s*:\s*(.+?)\s*$")
_CAPE_RE = re.compile(r"(?im)^\s*Cape\s*:\s*(.+?)\s*$")


def _extract_required_value(pattern: re.Pattern[str], description: str, label: str) -> str:
    match = pattern.search(description)
    if match is None:
        raise ValueError(f"Could not find '{label}:' in Minecraft listing description")
    value = match.group(1).strip()
    if not value:
        raise ValueError(f"Minecraft listing description has an empty '{label}:' value")
    return value


def resolve_minecraft_selections(listing: G2GListingData) -> MinecraftOfferSelections:
    description = str(listing.description).strip()
    if not description:
        raise ValueError("Minecraft listing description is empty; cannot resolve G2G selections")

    version = _extract_required_value(_EDITION_RE, description, "Edition")
    if version not in {"PC - Java", "PC - Java+Bedrock"}:
        raise ValueError(f"Unsupported Minecraft edition in description: {version!r}")

    server = _extract_required_value(_SERVER_RE, description, "Server")
    if server not in SERVER_DATASET_IDS:
        raise ValueError(f"Unsupported Minecraft server in description: {server!r}")

    rank = _extract_required_value(_RANK_RE, description, "Rank")
    if rank != "UnRanked":
        raise ValueError(f"Unsupported Minecraft rank in description: {rank!r}")

    cape = _extract_required_value(_CAPE_RE, description, "Cape")
    if cape not in {"0", "1", "2", "3", "4", "5+"}:
        raise ValueError(f"Unsupported Minecraft cape value in description: {cape!r}")

    return MinecraftOfferSelections(
        version=version,
        server=server,
        rank=rank,
        cape=cape,
    )
