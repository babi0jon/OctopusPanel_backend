from __future__ import annotations

from app.services.g2g.posters.base_poster import BaseG2GPoster
from app.services.g2g.posters.minecraft.payload import build_minecraft_offer_payload


class MinecraftPoster(BaseG2GPoster):
    category_name = "minecraft"
    implemented = False

    async def create_offer(self) -> str:
        response = await self.session.post(
            "/offer?v=v2",
            json=build_minecraft_offer_payload(self.profile, self.listing),
        )
        response.raise_for_status()

        data = response.json()
        payload = data.get("payload") if isinstance(data, dict) else None
        offer_id = str(payload.get("offer_id") or "").strip() if isinstance(payload, dict) else ""
        if not offer_id:
            raise RuntimeError(f"G2G offer create response did not include offer_id: {data!r}")
        return offer_id
