from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.services.listingbuilder.spintax import render_spintax
from app.services.listingbuilder.template_loader import load_description_template


MAX_DESCRIPTION_GAMES = 3


def build_description(item: dict[str, Any]) -> str:
    _, bottom_text = load_description_template("roblox")

    registration_date = datetime.fromtimestamp(
        int(item["roblox_register_date"]),
        tz=timezone.utc,
    ).strftime("%d %b %Y")
    verification = "Yes" if int(item["roblox_age_verified"]) > 0 else "No"
    mail_confirmed = "Yes" if int(item["roblox_email_verified"]) > 0 else "No"

    donations = sorted(
        item["robloxGameDonations"],
        key=lambda entry: int(entry["amount"]),
        reverse=True,
    )

    lines = [
        "━━━━ ✮ Roblox - Account ✮ ━━━━",
        "The account is Available, please don't hesitate to contact us, if you have any question.",
        "",
        f"Offer #{item['item_id']}",
        f"Registration date: {registration_date}",
        f"Region: {item['roblox_country']}",
        f"Nickname: {item['roblox_username']}",
        f"Age group: {item['roblox_age_group']}",
        f"Verification: {verification}",
        f"Mail confirmed: {mail_confirmed}",
        "",
        "━━━━ ✮ Items/Balance ✮ ━━━━",
        f"Price of inventory: {item['roblox_inventory_price']}",
        f"Total robux: {item['roblox_robux']}",
        f"RAP UGC: {item['roblox_ugc_limited_price']}",
        f"Offsale items: {item['roblox_offsale_count']}",
        "",
        "━━━━ ✮ Spend in games ✮ ━━━━",
    ]

    for entry in donations[:MAX_DESCRIPTION_GAMES]:
        lines.append(f"{entry['title']}: {int(entry['amount'])}")

    rendered_bottom = render_spintax(bottom_text).strip()
    if rendered_bottom:
        lines.append("")
        lines.append(rendered_bottom)

    return "\n".join(lines).strip()


__all__ = ["MAX_DESCRIPTION_GAMES", "build_description"]
