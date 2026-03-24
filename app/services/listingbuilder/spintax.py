from __future__ import annotations

import random
import re


_SPINTAX_PATTERN = re.compile(r"\{([^{}]+)\}")


def render_spintax(text: str) -> str:
    rendered_text = str(text or "")

    while True:
        match = _SPINTAX_PATTERN.search(rendered_text)
        if match is None:
            return rendered_text

        options = [option for option in match.group(1).split("|")]
        replacement = random.choice(options) if options else ""
        rendered_text = (
            rendered_text[: match.start()]
            + replacement
            + rendered_text[match.end() :]
        )
