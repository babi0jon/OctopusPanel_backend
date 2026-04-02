from __future__ import annotations

from typing import Any

from app.services.listingbuilder.fortnite_common import (
    can_change_email,
    format_change_email_date,
    get_cosmetic_titles,
    get_count,
    get_platform_display,
)


MAX_DESCRIPTION_LEN = 5000

WARNING_TEXT = (
    "For any issue do not contact EPIC GAMES because buying and selling accounts is prohibited by "
    "Epic Games policy. Any request may lead to account blocking. If your account is blocked due to "
    "contacting Epic support, you will not be covered!"
)

FOOTER_TEXT = "Message me for full item list. There is no enough space in description."


def _format_titles(label: str, titles: list[str]) -> str:
    return f"{label} - {', '.join(titles)}" if titles else f"{label} -"


def _render_description(
    *,
    intro_lines: list[str],
    section_order: list[str],
    selected_titles: dict[str, list[str]],
    include_footer: bool,
) -> str:
    lines = list(intro_lines)
    for section_name in section_order:
        lines.append(_format_titles(section_name, selected_titles[section_name]))

    if include_footer:
        lines.extend(("", FOOTER_TEXT))

    return "\n".join(lines).strip()


def _fit_titles_with_limit(
    *,
    intro_lines: list[str],
    all_titles: dict[str, list[str]],
    section_order: list[str],
    include_footer: bool,
) -> dict[str, list[str]]:
    selected_titles = {section_name: [] for section_name in section_order}
    next_index = {section_name: 0 for section_name in section_order}

    while True:
        progressed = False
        for section_name in section_order:
            titles = all_titles[section_name]
            index = next_index[section_name]
            if index >= len(titles):
                continue

            selected_titles[section_name].append(titles[index])
            candidate = _render_description(
                intro_lines=intro_lines,
                section_order=section_order,
                selected_titles=selected_titles,
                include_footer=include_footer,
            )
            if len(candidate) <= MAX_DESCRIPTION_LEN:
                next_index[section_name] = index + 1
                progressed = True
                continue

            selected_titles[section_name].pop()

        if not progressed:
            return selected_titles


def build_description(item: dict[str, Any]) -> str:
    source_item_id = str(item.get("item_id") or item.get("source_item_id") or "").strip()
    skin_titles = get_cosmetic_titles(item, "fortniteSkins")
    pickaxe_titles = get_cosmetic_titles(item, "fortnitePickaxe")
    emote_titles = get_cosmetic_titles(item, "fortniteDance")
    glider_titles = get_cosmetic_titles(item, "fortniteGliders")
    skin_count = get_count(item, "fortnite_skin_count")
    pickaxe_count = get_count(item, "fortnite_pickaxe_count")
    emote_count = get_count(item, "fortnite_dance_count")
    glider_count = get_count(item, "fortnite_glider_count")

    can_change_mail = can_change_email(item)
    email_change_status = "Can change mail now" if can_change_mail else "Can't change mail"
    email_change_date = format_change_email_date(item)
    access_text = (
        "Full Access(Epic Games and Email Data Changeable)"
        if can_change_mail
        else "Full Access(Epic Games and Email Data Not Changeable)"
    )
    email_change_line = f"Email change date - {email_change_date}"
    if email_change_date != "Can change now":
        email_change_line = f"{email_change_line} ({email_change_status})"

    intro_lines = [
        f"Offer #{source_item_id}",
        f"PickAxes - {pickaxe_count}, Emotes - {emote_count}, Skins - {skin_count}, Gliders - {glider_count}",
    ]
    intro_lines.extend(
        [
            "",
            access_text,
            "",
            email_change_line,
            "",
            f"Platforms you can play with this account - {get_platform_display(item)}",
            "",
            WARNING_TEXT,
            "",
        ]
    )

    section_order = ["Skins", "Pickaxes", "Emotes", "Gliders"]
    all_titles = {
        "Skins": skin_titles,
        "Pickaxes": pickaxe_titles,
        "Emotes": emote_titles,
        "Gliders": glider_titles,
    }

    full_description = _render_description(
        intro_lines=intro_lines,
        section_order=section_order,
        selected_titles=all_titles,
        include_footer=False,
    )
    if len(full_description) <= MAX_DESCRIPTION_LEN:
        return full_description

    minimum_with_footer = _render_description(
        intro_lines=intro_lines,
        section_order=section_order,
        selected_titles={section_name: [] for section_name in section_order},
        include_footer=True,
    )
    include_footer = len(minimum_with_footer) <= MAX_DESCRIPTION_LEN

    selected_titles = _fit_titles_with_limit(
        intro_lines=intro_lines,
        all_titles=all_titles,
        section_order=section_order,
        include_footer=include_footer,
    )

    has_truncation = any(
        len(selected_titles[section_name]) < len(all_titles[section_name])
        for section_name in section_order
    )

    final_description = _render_description(
        intro_lines=intro_lines,
        section_order=section_order,
        selected_titles=selected_titles,
        include_footer=include_footer and has_truncation,
    )

    if len(final_description) > MAX_DESCRIPTION_LEN:
        final_description = final_description[:MAX_DESCRIPTION_LEN].rstrip()

    return final_description


__all__ = ["build_description"]
