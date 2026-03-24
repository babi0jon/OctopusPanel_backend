from __future__ import annotations

from typing import Any

from app.services.listingbuilder.spintax import render_spintax
from app.services.listingbuilder.template_loader import load_description_template


def build_description(item: dict[str, Any]) -> str:
    top_text, bottom_text = load_description_template("fortnite")
    lines: list[str] = []

    top_section = render_spintax(top_text).strip()
    if top_section:
        lines.append(top_section)

    raw_description = str(item.get("description") or "").strip()
    if raw_description:
        if lines:
            lines.append("")
        lines.append(raw_description)

    bottom_section = render_spintax(bottom_text).strip()
    if bottom_section:
        if lines:
            lines.append("")
        lines.append(bottom_section)

    return "\n".join(lines).strip()


__all__ = ["build_description"]
