from __future__ import annotations

from dataclasses import dataclass

from app.services.g2g.types import G2GListingData


@dataclass(frozen=True)
class MinecraftOfferSelections:
    version: str
    server: str
    rank: str
    cape: str


def resolve_minecraft_selections(listing: G2GListingData) -> MinecraftOfferSelections:
    if str(listing.minecraft_subscription_name).strip() == "Xbox Game Pass Ultimate":
        raise ValueError("Xbox Game Pass Ultimate is not supported on G2G")
    raise NotImplementedError("Minecraft attribute resolution is not connected yet")
