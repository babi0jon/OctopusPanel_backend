from __future__ import annotations

import json
import sys
from pathlib import Path

from app.config import get_settings
from app.services.lolz.client import LolzClient


def main() -> None:
    item_id = sys.argv[1].strip() if len(sys.argv) > 1 else input("LOLZ item id: ").strip()
    if not item_id:
        raise ValueError("LOLZ item id is required")

    settings = get_settings()
    if not settings.lolz_api_token:
        raise ValueError("LOLZ API token is empty in config")

    client = LolzClient(api_key=settings.lolz_api_token)
    payload = client.get_item(item_id=item_id, currency="usd")

    output_path = Path(__file__).resolve().parent / f"minecraft_payload_{item_id}.json"
    output_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(json.dumps(payload, indent=2, ensure_ascii=False))
    print()
    print(f"Saved to: {output_path}")


if __name__ == "__main__":
    main()
