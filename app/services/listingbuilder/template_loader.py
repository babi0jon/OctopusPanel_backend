from __future__ import annotations

from functools import lru_cache
from pathlib import Path


TEMPLATE_SEPARATOR = "-----"


def _get_descriptions_directory() -> Path:
    return Path(__file__).resolve().parents[3] / "config" / "descriptions"


def _get_template_path(category_name: str) -> Path:
    normalized_category_name = str(category_name or "").strip().lower()
    if not normalized_category_name:
        raise ValueError("Category name is required for description templates")
    return _get_descriptions_directory() / f"{normalized_category_name}.txt"


@lru_cache(maxsize=None)
def load_description_template(category_name: str) -> tuple[str, str]:
    template_path = _get_template_path(category_name)
    if not template_path.exists():
        raise FileNotFoundError(f"Description template not found: {template_path}")

    lines = template_path.read_text(encoding="utf-8").splitlines()

    for index, line in enumerate(lines):
        if line.strip() != TEMPLATE_SEPARATOR:
            continue

        top_text = "\n".join(lines[:index]).strip("\n")
        bottom_text = "\n".join(lines[index + 1 :]).strip("\n")
        return top_text, bottom_text

    raise ValueError(
        f"Description template must contain a '{TEMPLATE_SEPARATOR}' separator: {template_path}"
    )
