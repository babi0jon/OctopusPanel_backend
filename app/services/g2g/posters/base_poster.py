from __future__ import annotations

from abc import ABC, abstractmethod

from app.services.g2g.session_manager.profile_info import G2GProfileInfo
from app.services.g2g.session_manager.session import G2GSession
from app.services.g2g.types import G2GListingData


class BaseG2GPoster(ABC):
    category_name = ""

    def __init__(
        self,
        *,
        session: G2GSession,
        profile: G2GProfileInfo,
        listing: G2GListingData,
    ) -> None:
        self.session = session
        self.profile = profile
        self.listing = listing

    @abstractmethod
    async def create_offer(self) -> str:
        pass
