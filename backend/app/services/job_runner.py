import logging
from typing import Any, Dict

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.schemas.collector import CollectorRunRequest
from app.schemas.data_quality_review import DataQualityReviewRunRequest
from app.schemas.source_url_review import SourceUrlReviewCandidateRunRequest, SourceUrlReviewRunRequest
from app.services.collector_service import CollectorService
from app.services.data_quality_review_service import DataQualityReviewService
from app.services.job_service import JobService
from app.services.source_url_review_service import SourceUrlReviewService
from app.services.wechat_mp_service import WechatMpService


logger = logging.getLogger(__name__)


def _as_int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def quality_review_limit(payload: Dict[str, Any], default_limit: int) -> int:
    changed = _as_int(payload.get("total_ingested")) + _as_int(payload.get("total_updated"))
    return min(max(changed, default_limit, 20), 100)


async def run_implicit_quality_reviews(db, limit: int, render_js: bool = False) -> Dict[str, Any]:
    review_limit = min(max(int(limit or 1), 1), 500)
    checks: Dict[str, Any] = {"limit": review_limit, "render_js": render_js}
    try:
        data_quality = await DataQualityReviewService(db).run(DataQualityReviewRunRequest(limit=review_limit))
        checks["data_quality"] = data_quality.model_dump(mode="json")
    except Exception as exc:  # pragma: no cover - defensive evidence path
        await _rollback_if_possible(db)
        checks["data_quality_error"] = str(exc)
    try:
        source_url = await SourceUrlReviewService(db).run(
            SourceUrlReviewRunRequest(limit=review_limit, render_js=render_js)
        )
        checks["source_url"] = source_url.model_dump(mode="json")
    except Exception as exc:  # pragma: no cover - defensive evidence path
        await _rollback_if_possible(db)
        checks["source_url_error"] = str(exc)
    return checks


async def _rollback_if_possible(db) -> None:
    rollback = getattr(db, "rollback", None)
    if not rollback:
        return
    await rollback()


async def run_job(job_id: str) -> None:
    jobs = JobService()
    current = await jobs.get(job_id)
    if not current or current.status != "pending":
        logger.info("job skipped: id=%s status=%s", job_id, current.status if current else "missing")
        return
    job = await jobs.mark_running(job_id)
    logger.info("job started: id=%s kind=%s source=%s", job.id, job.kind, job.source or "")
    try:
        if job.kind == "collector":
            async with AsyncSessionLocal() as db:
                result = await CollectorService(db).run(
                    CollectorRunRequest(source=job.source, pages=job.pages, limit=job.limit),
                    job_id=job_id,
                )
                payload: Dict[str, Any] = result.model_dump()
                payload["quality_checks"] = await run_implicit_quality_reviews(
                    db,
                    limit=quality_review_limit(payload, job.limit),
                    render_js=bool((job.params or {}).get("quality_render_js", False)),
                )
            failed = [item for item in payload["items"] if item.get("error")]
            status = "partial_failed" if failed else "success"
            await jobs.finish(job_id, status, payload)
            return

        if job.kind == "wechat_mp":
            api_base_url = str((job.params or {}).get("api_base_url") or get_settings().api_base_url)
            result = await WechatMpService().run_sync(api_base_url=api_base_url)
            payload = result.model_dump()
            async with AsyncSessionLocal() as db:
                payload["quality_checks"] = await run_implicit_quality_reviews(
                    db,
                    limit=quality_review_limit(payload, job.limit),
                    render_js=bool((job.params or {}).get("quality_render_js", False)),
                )
            await jobs.finish(job_id, "success", payload)
            logger.info("job succeeded: id=%s kind=%s", job.id, job.kind)
            return

        if job.kind == "attachment_archive":
            from app.services.attachment_archive_service import AttachmentArchiveService

            async with AsyncSessionLocal() as db:
                result = await AttachmentArchiveService(db).archive_pending(limit=job.limit)
            await jobs.finish(job_id, "success", result)
            return

        if job.kind == "retention_archive":
            from app.services.retention_service import RetentionPolicy, RetentionService

            policy = RetentionPolicy(
                batch_size=max(job.limit, 1),
                **{
                    key: int(value)
                    for key, value in (job.params or {}).items()
                    if key
                    in {
                        "hot_tender_days",
                        "source_success_log_days",
                        "source_failed_log_days",
                        "schedule_success_log_days",
                        "schedule_failed_log_days",
                        "retention_log_days",
                    }
                    and value is not None
                },
            )
            async with AsyncSessionLocal() as db:
                result = await RetentionService(db).run(policy)
            await jobs.finish(job_id, "success", result.model_dump(mode="json"))
            return

        if job.kind == "opensearch_reindex":
            from app.services.search import reindex_tenders

            async with AsyncSessionLocal() as db:
                result = await reindex_tenders(db, batch_size=max(job.limit, 1))
            await jobs.finish(job_id, "success", result)
            return

        if job.kind == "opportunity_deadline_reminder":
            from app.services.opportunity_service import OpportunityService

            async with AsyncSessionLocal() as db:
                result = await OpportunityService(db).run_deadline_reminders(limit=max(job.limit, 1))
            await jobs.finish(job_id, "success", result.model_dump(mode="json"))
            return

        if job.kind == "source_url_review":
            params = job.params or {}
            if params.get("action") == "discover_candidates":
                async with AsyncSessionLocal() as db:
                    result = await SourceUrlReviewService(db).discover_candidates(
                        SourceUrlReviewCandidateRunRequest(
                            limit=max(job.limit, 1),
                            status=params.get("status"),
                            review_status=params.get("review_status", "pending"),
                        )
                    )
                await jobs.finish(job_id, "success", result.model_dump(mode="json"))
                return
            render_js = bool(params.get("render_js", True))
            async with AsyncSessionLocal() as db:
                result = await SourceUrlReviewService(db).run(
                    SourceUrlReviewRunRequest(
                        limit=max(job.limit, 1),
                        render_js=render_js,
                        status=params.get("status"),
                        review_status=params.get("review_status"),
                    )
                )
            await jobs.finish(job_id, "success", result.model_dump(mode="json"))
            return

        if job.kind == "data_quality_review":
            async with AsyncSessionLocal() as db:
                result = await DataQualityReviewService(db).run(DataQualityReviewRunRequest(limit=max(job.limit, 1)))
            await jobs.finish(job_id, "success", result.model_dump(mode="json"))
            return

        raise ValueError(f"Unsupported job kind: {job.kind}")
    except Exception as exc:
        logger.exception("job failed: id=%s kind=%s", job.id, job.kind)
        await jobs.fail(job_id, str(exc))
