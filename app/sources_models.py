from __future__ import annotations

from sqlalchemy import Boolean, Float, String
from sqlalchemy.orm import Mapped, mapped_column

from app.sources_database import SourcesBase


class ParseSource(SourcesBase):
    __tablename__ = "parse_sources"

    link: Mapped[str] = mapped_column(String(2048), primary_key=True)
    platform: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    notes: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    markup: Mapped[float] = mapped_column(Float, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)

    def __repr__(self) -> str:
        return f"<ParseSource platform={self.platform!r} enabled={self.enabled} link={self.link!r}>"
