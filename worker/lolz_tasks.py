from __future__ import annotations

import asyncio
import base64
from pathlib import Path
from typing import Any

from app.config import AppSettings, get_settings
from app.models import JobStatus
from app.paths import DROPBOX_IMAGES_DIR
from app.queries.listings import (
    count_listings_for_parse_run,
    persist_parse_results,
)
from app.queries.parse_sources import load_enabled_parse_sources_snapshot
from app.queries.parse_runs import create_parse_run, finish_parse_run, touch_parse_run_finished
from app.services.dropbox_imguploader.main import IMAGE_TYPES
from app.services.dropbox_imguploader.upload import save_fortnite_images
from app.services.lolz.client import LolzClient
from app.services.lolz.parsing import parse_rows_from_links
from utils.logger import get_logger, reset_job_id, set_job_id
from worker.job_utils import set_job_status


logger = get_logger(__name__)
FORTNITE_CATEGORY = "fortnite"
IMAGES_DIR = Path(DROPBOX_IMAGES_DIR)


def _can_upload(settings: AppSettings) -> bool:
    return all(
        (
            settings.dropbox_app_key,
            settings.dropbox_app_secret,
            settings.dropbox_refresh_token,
        )
    )


def _upload_fortnite_item_images(
    item_id: str,
    row: dict[str, Any],
    *,
    client: LolzClient,
    settings: AppSettings,
) -> bool:
    if row.get("marketplace_category") != FORTNITE_CATEGORY:
        return False

    output_path = IMAGES_DIR / f"{item_id}.json"
    if output_path.exists():
        logger.info("Fortnite Dropbox images already exist: %s", item_id)
        return False

    logger.info("Uploading Fortnite Dropbox images: %s", item_id)
    images = _load_item_images(item_id, client=client)
    save_fortnite_images(item_id, images, settings=settings)
    logger.info("Uploaded Fortnite Dropbox images: %s", item_id)
    return True


def _load_item_images(item_id: str, *, client: LolzClient) -> dict[str, bytes]:
    images: dict[str, bytes] = {}
    for image_type in IMAGE_TYPES:
        images[image_type] = _load_item_image(item_id, image_type=image_type, client=client)
    return images


def _load_item_image(item_id: str, *, image_type: str, client: LolzClient) -> bytes:
    payload = client.get_item_image(item_id, image_type=image_type)
    base64_payload = payload.get("base64")
    if not base64_payload:
        raise RuntimeError(f"LOLZ image response missing base64 payload for {item_id}/{image_type}")
    if not isinstance(base64_payload, str):
        raise RuntimeError(f"LOLZ image payload is not string for {item_id}/{image_type}")
    if base64_payload.startswith("data:image/"):
        base64_payload = base64_payload.split(",", 1)[1]

    image_bytes = base64.b64decode(base64_payload)
    if not image_bytes:
        raise RuntimeError(f"LOLZ image payload decoded to empty bytes for {item_id}/{image_type}")
    return image_bytes


async def run_lolz_parse(
    ctx: dict[str, Any],
    *,
    max_accounts_per_link: int,
    selected_categories: list[str] | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    job_id = str(ctx.get("job_id") or "")
    parse_run_id: int | None = None
    job_context_token = set_job_id(job_id)
    upload_stats = {
        "candidates": 0,
        "uploaded": 0,
    }

    try:
        logger.info(
            "Starting LOLZ parse job: job_id=%s max_accounts_per_link=%s",
            job_id or "-",
            max_accounts_per_link,
        )

        if not settings.lolz_api_token:
            raise ValueError("LOLZ API token is empty. Update config before running parse jobs.")

        if job_id:
            await set_job_status(job_id=job_id, job_type="lolz_parse", status=JobStatus.in_progress)

        parse_sources = await load_enabled_parse_sources_snapshot(
            selected_categories=selected_categories,
        )
        if not parse_sources:
            raise ValueError("No enabled parse sources configured")
        links_file_content = "\n".join(
            f"{source.link};{format(source.markup, 'g')}"
            for source in parse_sources
        )
        parse_run_id = await create_parse_run(links_file_content=links_file_content)

        lolz_client = LolzClient(api_key=settings.lolz_api_token)

        on_item_accepted = None
        if _can_upload(settings):
            def on_item_accepted(item_id: str, row: dict[str, Any]) -> None:
                if row.get("marketplace_category") != FORTNITE_CATEGORY:
                    return
                upload_stats["candidates"] += 1
                if _upload_fortnite_item_images(
                    item_id,
                    row,
                    client=lolz_client,
                    settings=settings,
                ):
                    upload_stats["uploaded"] += 1
        else:
            logger.warning(
                "Skipping Fortnite Dropbox image upload because Dropbox settings are incomplete"
            )

        parse_result = await asyncio.to_thread(
            parse_rows_from_links,
            links_with_markup=[(source.link, source.markup) for source in parse_sources],
            token=settings.lolz_api_token,
            client=lolz_client,
            existing_item_ids=set(),
            max_accounts_per_link=max_accounts_per_link,
            on_item_accepted=on_item_accepted,
        )
        rows = list(parse_result["rows"])

        created_count, updated_count = await persist_parse_results(
            parse_run_id=parse_run_id,
            rows=rows,
        )
        persisted_row_count = await count_listings_for_parse_run(parse_run_id=parse_run_id)
        if rows and persisted_row_count <= 0:
            raise RuntimeError(
                f"Parse run {parse_run_id} produced {len(rows)} row(s) but no listings were persisted"
            )

        await finish_parse_run(
            parse_run_id=parse_run_id,
            total_items=len(rows),
            new_items=created_count,
        )

        payload = {
            "parse_run_id": parse_run_id,
            "new_items": created_count,
            "updated_items": updated_count,
            "rows": len(rows),
            "fortnite_dropbox_candidates": upload_stats["candidates"],
            "fortnite_dropbox_uploaded": upload_stats["uploaded"],
            "fortnite_dropbox_failed": upload_stats["candidates"] - upload_stats["uploaded"],
        }
        if job_id:
            await set_job_status(
                job_id=job_id,
                job_type="lolz_parse",
                status=JobStatus.complete,
                result=payload,
            )
        logger.info(
            "Completed LOLZ parse job: job_id=%s parse_run_id=%s rows=%s new_items=%s",
            job_id or "-",
            parse_run_id,
            len(rows),
            created_count,
        )
        return payload
    except Exception as exc:
        if parse_run_id is not None:
            await touch_parse_run_finished(parse_run_id=parse_run_id)

        if job_id:
            await set_job_status(
                job_id=job_id,
                job_type="lolz_parse",
                status=JobStatus.failed,
                result={"error": str(exc), "parse_run_id": parse_run_id},
            )
        logger.exception(
            "LOLZ parse job failed: job_id=%s parse_run_id=%s error=%s",
            job_id or "-",
            parse_run_id,
            exc,
        )
        raise
    finally:
        reset_job_id(job_context_token)
