from __future__ import annotations

import asyncio
from typing import Any

from app.config import get_settings
from app.models import JobStatus
from app.queries.listings import count_listings_for_parse_run, persist_parse_results
from app.queries.parse_sources import load_enabled_parse_sources_snapshot
from app.queries.parse_runs import create_parse_run, finish_parse_run, touch_parse_run_finished
from app.services.lolz.parsing import parse_rows_from_links
from utils.logger import get_logger, reset_job_id, set_job_id
from worker.job_utils import set_job_status


logger = get_logger(__name__)


async def run_lolz_parse(
    ctx: dict[str, Any],
    *,
    max_accounts_per_link: int,
) -> dict[str, Any]:
    settings = get_settings()
    job_id = str(ctx.get("job_id") or "")
    parse_run_id: int | None = None
    job_context_token = set_job_id(job_id)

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

        parse_sources = await load_enabled_parse_sources_snapshot()
        if not parse_sources:
            raise ValueError("No enabled parse sources configured")
        links_file_content = "\n".join(
            f"{source.link};{format(source.markup, 'g')}"
            for source in parse_sources
        )
        parse_run_id = await create_parse_run(links_file_content=links_file_content)

        parse_result = await asyncio.to_thread(
            parse_rows_from_links,
            links_with_markup=[(source.link, source.markup) for source in parse_sources],
            token=settings.lolz_api_token,
            existing_item_ids=set(),
            max_accounts_per_link=max_accounts_per_link,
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
            "rows": len(rows),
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
