from datetime import datetime, timedelta, timezone
from typing import List, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.scheduled_task import ScheduledTask
from app.models.scheduled_task_run_log import ScheduledTaskRunLog
from app.schemas.job import JobCreate, JobRead
from app.schemas.schedule import (
    DefaultScheduleResponse,
    ScheduleSummary,
    ScheduledTaskCreate,
    ScheduledTaskRunLogRead,
    ScheduledTaskUpdate,
    SchedulerTickResponse,
)
from app.services.job_service import JobService


TERMINAL_JOB_STATUSES = {"success", "partial_failed", "failed"}
RUNNING_JOB_STATUSES = {"pending", "running"}
HIDDEN_REVIEW_KINDS = ("data_quality_review",)

DEFAULT_SCHEDULES = [
    ScheduledTaskCreate(
        name="每日同步公开源",
        kind="collector",
        source="public",
        pages=1,
        limit=20,
        schedule_type="daily",
        daily_time="07:30",
        timezone="Asia/Shanghai",
        max_retries=1,
    ),
    ScheduledTaskCreate(
        name="每日同步商业可见",
        kind="collector",
        source="commercial_visible",
        pages=1,
        limit=20,
        schedule_type="daily",
        daily_time="08:00",
        timezone="Asia/Shanghai",
        max_retries=1,
    ),
    ScheduledTaskCreate(
        name="每日同步微信公众号",
        kind="wechat_mp",
        pages=1,
        limit=20,
        schedule_type="daily",
        daily_time="08:30",
        timezone="Asia/Shanghai",
        max_retries=1,
    ),
    ScheduledTaskCreate(
        name="每日附件归档",
        kind="attachment_archive",
        pages=1,
        limit=50,
        schedule_type="daily",
        daily_time="21:30",
        timezone="Asia/Shanghai",
        max_retries=1,
    ),
    ScheduledTaskCreate(
        name="每晚重建 OpenSearch 索引",
        kind="retention_archive",
        pages=1,
        limit=100,
        schedule_type="daily",
        daily_time="22:30",
        timezone="Asia/Shanghai",
        max_retries=0,
    ),
    ScheduledTaskCreate(
        name="Daily OpenSearch reindex",
        kind="opensearch_reindex",
        pages=1,
        limit=100,
        schedule_type="daily",
        daily_time="23:30",
        timezone="Asia/Shanghai",
        max_retries=0,
    ),
    ScheduledTaskCreate(
        name="Opportunity deadline reminders",
        kind="opportunity_deadline_reminder",
        pages=1,
        limit=50,
        schedule_type="daily",
        daily_time="09:00",
        timezone="Asia/Shanghai",
        max_retries=1,
    ),
    ScheduledTaskCreate(
        name="每日浏览器复核源链接",
        kind="source_url_review",
        pages=1,
        limit=20,
        params={"render_js": True, "status": "needs_render", "review_status": "pending"},
        schedule_type="daily",
        daily_time="10:00",
        timezone="Asia/Shanghai",
        max_retries=1,
    ),
]


for default_task in DEFAULT_SCHEDULES:
    if default_task.kind == "retention_archive":
        default_task.name = "Daily retention archive"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ScheduleService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.jobs = JobService()

    async def list(self) -> List[ScheduledTask]:
        await self.refresh_last_jobs()
        result = await self.db.execute(
            select(ScheduledTask)
            .where(ScheduledTask.kind.notin_(HIDDEN_REVIEW_KINDS))
            .order_by(ScheduledTask.created_at.desc())
        )
        return list(result.scalars().all())

    async def get(self, task_id: str) -> Optional[ScheduledTask]:
        result = await self.db.execute(select(ScheduledTask).where(ScheduledTask.id == task_id))
        task = result.scalar_one_or_none()
        if task:
            await self.refresh_last_jobs([task])
        return task

    async def create(self, payload: ScheduledTaskCreate) -> ScheduledTask:
        self._validate_payload(payload)
        task = ScheduledTask(**payload.model_dump(mode="json"))
        task.next_run_at = self.compute_next_run(task)
        self.db.add(task)
        await self.db.commit()
        await self.db.refresh(task)
        return task

    async def create_defaults(self) -> DefaultScheduleResponse:
        created: List[ScheduledTask] = []
        skipped: List[ScheduledTask] = []
        for payload in DEFAULT_SCHEDULES:
            existing = await self._get_by_name(payload.name)
            if existing:
                skipped.append(existing)
                continue
            task = ScheduledTask(**payload.model_dump(mode="json"))
            task.next_run_at = self.compute_next_run(task)
            self.db.add(task)
            created.append(task)
        if created:
            await self.db.commit()
            for task in created:
                await self.db.refresh(task)
        return DefaultScheduleResponse(created=created, skipped=skipped)

    async def update(self, task: ScheduledTask, payload: ScheduledTaskUpdate) -> ScheduledTask:
        for key, value in payload.model_dump(exclude_unset=True, mode="json").items():
            setattr(task, key, value)
        self._validate_task(task)
        task.next_run_at = self.compute_next_run(task)
        await self.db.commit()
        await self.db.refresh(task)
        return task

    async def delete(self, task_id: str) -> None:
        await self.db.execute(delete(ScheduledTask).where(ScheduledTask.id == task_id))
        await self.db.commit()

    async def summary(self) -> ScheduleSummary:
        await self.refresh_last_jobs()
        now = utc_now()
        health_cutoff = now - timedelta(hours=24)

        total = await self.db.scalar(
            select(func.count(ScheduledTask.id)).where(ScheduledTask.kind.notin_(HIDDEN_REVIEW_KINDS))
        )
        active = await self.db.scalar(
            select(func.count(ScheduledTask.id))
            .where(ScheduledTask.kind.notin_(HIDDEN_REVIEW_KINDS))
            .where(ScheduledTask.status == "active")
        )
        due_now = await self.db.scalar(
            select(func.count(ScheduledTask.id))
            .where(ScheduledTask.kind.notin_(HIDDEN_REVIEW_KINDS))
            .where(ScheduledTask.status == "active")
            .where(ScheduledTask.next_run_at.is_not(None))
            .where(ScheduledTask.next_run_at <= now)
        )
        running = await self.db.scalar(
            select(func.count(ScheduledTask.id))
            .where(ScheduledTask.kind.notin_(HIDDEN_REVIEW_KINDS))
            .where(ScheduledTask.last_status.in_(RUNNING_JOB_STATUSES))
        )
        failed = await self.db.scalar(
            select(func.count(ScheduledTask.id))
            .where(ScheduledTask.kind.notin_(HIDDEN_REVIEW_KINDS))
            .where(ScheduledTask.last_status.in_(["failed", "partial_failed"]))
        )
        next_run_at = await self.db.scalar(
            select(func.min(ScheduledTask.next_run_at))
            .where(ScheduledTask.kind.notin_(HIDDEN_REVIEW_KINDS))
            .where(ScheduledTask.status == "active")
            .where(ScheduledTask.next_run_at.is_not(None))
        )
        recent_total = await self.db.scalar(
            select(func.count(ScheduledTaskRunLog.id))
            .where(ScheduledTaskRunLog.kind.notin_(HIDDEN_REVIEW_KINDS))
            .where(ScheduledTaskRunLog.updated_at >= health_cutoff)
        )
        recent_failed = await self.db.scalar(
            select(func.count(ScheduledTaskRunLog.id))
            .where(ScheduledTaskRunLog.kind.notin_(HIDDEN_REVIEW_KINDS))
            .where(ScheduledTaskRunLog.updated_at >= health_cutoff)
            .where(ScheduledTaskRunLog.job_status.in_(["failed", "partial_failed"]))
        )
        recent_success = max(int(recent_total or 0) - int(recent_failed or 0), 0)
        return ScheduleSummary(
            total=int(total or 0),
            active=int(active or 0),
            paused=max(int(total or 0) - int(active or 0), 0),
            due_now=int(due_now or 0),
            running=int(running or 0),
            failed=int(failed or 0),
            recent_total=int(recent_total or 0),
            recent_success=recent_success,
            recent_failed=int(recent_failed or 0),
            recent_success_rate=success_rate(int(recent_total or 0), int(recent_failed or 0)),
            next_run_at=next_run_at,
        )

    async def list_run_logs(self, task_id: str, limit: int = 50) -> List[ScheduledTaskRunLogRead]:
        task = await self.get(task_id)
        if not task:
            return []
        result = await self.db.execute(
            select(ScheduledTaskRunLog)
            .where(ScheduledTaskRunLog.scheduled_task_id == task_id)
            .order_by(ScheduledTaskRunLog.created_at.desc())
            .limit(limit)
        )
        logs = list(result.scalars().all())
        await self._refresh_logs(logs)
        return [await self._to_run_log_read(log) for log in logs]

    async def trigger_now(self, task: ScheduledTask) -> JobRead:
        job = await self._create_job(task, reason="manual")
        task.last_run_at = utc_now()
        task.last_job_id = job.id
        task.last_status = job.status
        task.last_error = None
        task.retry_count = 0
        await self.db.commit()
        return job

    async def tick(self, due_limit: int = 20) -> SchedulerTickResponse:
        refreshed = await self.refresh_last_jobs()
        retried_jobs = await self.retry_failed_jobs()
        created_jobs = await self.create_due_jobs(limit=due_limit)
        return SchedulerTickResponse(created_jobs=created_jobs, retried_jobs=retried_jobs, refreshed=refreshed)

    async def refresh_last_jobs(self, tasks: Optional[List[ScheduledTask]] = None) -> int:
        if tasks is None:
            result = await self.db.execute(select(ScheduledTask).where(ScheduledTask.last_job_id.is_not(None)))
            tasks = list(result.scalars().all())
        refreshed = 0
        for task in tasks:
            if not task.last_job_id:
                continue
            job = await self.jobs.get(task.last_job_id)
            if not job:
                if task.last_status in RUNNING_JOB_STATUSES:
                    task.last_status = "failed"
                    task.last_error = "任务记录已过期或丢失，已自动标记失败；请确认 worker 是否运行后重试"
                    refreshed += 1
                continue
            await self._update_run_log(job)
            if task.last_status != job.status or task.last_error != job.error:
                task.last_status = job.status
                task.last_error = job.error
                refreshed += 1
        if refreshed:
            await self.db.commit()
        return refreshed

    async def retry_failed_jobs(self) -> List[JobRead]:
        result = await self.db.execute(self._retry_failed_tasks_statement())
        jobs: List[JobRead] = []
        for task in result.scalars().all():
            job = await self._create_job(task, reason="retry")
            task.retry_count += 1
            task.last_job_id = job.id
            task.last_status = job.status
            task.last_error = None
            jobs.append(job)
        if jobs:
            await self.db.commit()
        return jobs

    async def create_due_jobs(self, limit: int = 20) -> List[JobRead]:
        now = utc_now()
        result = await self.db.execute(self._due_tasks_statement(now, limit=limit))
        jobs: List[JobRead] = []
        for task in result.scalars().all():
            if task.last_status in RUNNING_JOB_STATUSES:
                continue
            job = await self._create_job(task, reason="schedule")
            task.last_run_at = now
            task.last_job_id = job.id
            task.last_status = job.status
            task.last_error = None
            task.retry_count = 0
            task.next_run_at = self.compute_next_run(task, base=now)
            jobs.append(job)
        if jobs:
            await self.db.commit()
        return jobs

    def _retry_failed_tasks_statement(self):
        return (
            select(ScheduledTask)
            .where(ScheduledTask.status == "active")
            .where(ScheduledTask.kind.notin_(HIDDEN_REVIEW_KINDS))
            .where(ScheduledTask.last_status.in_(["failed", "partial_failed"]))
            .where(ScheduledTask.retry_count < ScheduledTask.max_retries)
            .order_by(ScheduledTask.updated_at.asc())
            .with_for_update(skip_locked=True)
        )

    def _due_tasks_statement(self, now: datetime, limit: int = 20):
        return (
            select(ScheduledTask)
            .where(ScheduledTask.status == "active")
            .where(ScheduledTask.kind.notin_(HIDDEN_REVIEW_KINDS))
            .where(ScheduledTask.next_run_at.is_not(None))
            .where(ScheduledTask.next_run_at <= now)
            .order_by(ScheduledTask.next_run_at.asc())
            .limit(limit)
            .with_for_update(skip_locked=True)
        )

    def compute_next_run(self, task: ScheduledTask, base: Optional[datetime] = None) -> Optional[datetime]:
        if task.status == "paused":
            return None
        base = base or utc_now()
        if task.schedule_type == "interval":
            minutes = task.interval_minutes or 60
            return base + timedelta(minutes=minutes)

        tz = self._timezone(task.timezone)
        local_now = base.astimezone(tz)
        hour, minute = self._parse_daily_time(task.daily_time or "07:30")
        candidate = local_now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if candidate <= local_now:
            candidate += timedelta(days=1)
        return candidate.astimezone(timezone.utc)

    async def _create_job(self, task: ScheduledTask, reason: str) -> JobRead:
        params = {
            **(task.params or {}),
            "scheduled_task_id": task.id,
            "scheduled_task_name": task.name,
            "schedule_reason": reason,
        }
        job = await self.jobs.create(
            JobCreate(kind=task.kind, source=task.source, pages=task.pages, limit=task.limit, params=params)
        )
        self.db.add(
            ScheduledTaskRunLog(
                scheduled_task_id=task.id,
                task_name=task.name,
                kind=task.kind,
                source=task.source,
                trigger_reason=reason,
                job_id=job.id,
                job_status=job.status,
                error_message=job.error,
            )
        )
        return job

    async def _get_by_name(self, name: str) -> Optional[ScheduledTask]:
        result = await self.db.execute(select(ScheduledTask).where(ScheduledTask.name == name))
        return result.scalar_one_or_none()

    async def _refresh_logs(self, logs: List[ScheduledTaskRunLog]) -> None:
        refreshed = 0
        for log in logs:
            job = await self.jobs.get(log.job_id)
            if not job:
                continue
            if log.job_status != job.status or log.error_message != job.error:
                log.job_status = job.status
                log.error_message = job.error
                refreshed += 1
        if refreshed:
            await self.db.commit()

    async def _update_run_log(self, job: JobRead) -> None:
        result = await self.db.execute(select(ScheduledTaskRunLog).where(ScheduledTaskRunLog.job_id == job.id))
        log = result.scalar_one_or_none()
        if not log:
            return
        log.job_status = job.status
        log.error_message = job.error

    async def _to_run_log_read(self, log: ScheduledTaskRunLog) -> ScheduledTaskRunLogRead:
        job = await self.jobs.get(log.job_id)
        duration = job_duration_seconds(job) if job else None
        return ScheduledTaskRunLogRead(
            id=log.id,
            scheduled_task_id=log.scheduled_task_id,
            task_name=log.task_name,
            kind=log.kind,
            source=log.source,
            trigger_reason=log.trigger_reason,
            job_id=log.job_id,
            job_status=job.status if job else log.job_status,
            error_message=job.error if job else log.error_message,
            job_started_at=job.started_at if job else None,
            job_finished_at=job.finished_at if job else None,
            duration_seconds=duration,
            result_summary=summarize_job_result(job.result if job else None),
            created_at=log.created_at,
            updated_at=log.updated_at,
        )

    def _validate_payload(self, payload: ScheduledTaskCreate) -> None:
        self._validate_values(
            kind=payload.kind,
            source=payload.source,
            schedule_type=payload.schedule_type,
            daily_time=payload.daily_time,
            interval_minutes=payload.interval_minutes,
            timezone_name=payload.timezone,
        )

    def _validate_task(self, task: ScheduledTask) -> None:
        self._validate_values(
            kind=task.kind,
            source=task.source,
            schedule_type=task.schedule_type,
            daily_time=task.daily_time,
            interval_minutes=task.interval_minutes,
            timezone_name=task.timezone,
        )

    def _validate_values(
        self,
        kind: str,
        source: Optional[str],
        schedule_type: str,
        daily_time: Optional[str],
        interval_minutes: Optional[int],
        timezone_name: str,
    ) -> None:
        if kind in HIDDEN_REVIEW_KINDS:
            raise ValueError("quality review schedules are handled by data source sync")
        if kind == "collector" and not source:
            raise ValueError("collector schedule requires source")
        if schedule_type == "daily":
            self._parse_daily_time(daily_time or "")
        elif schedule_type == "interval":
            if not interval_minutes:
                raise ValueError("interval schedule requires interval_minutes")
        else:
            raise ValueError(f"Unsupported schedule type: {schedule_type}")
        self._timezone(timezone_name)

    def _parse_daily_time(self, value: str) -> tuple[int, int]:
        try:
            hour_text, minute_text = value.split(":", 1)
            hour = int(hour_text)
            minute = int(minute_text)
        except (AttributeError, TypeError, ValueError) as exc:
            raise ValueError("daily_time must use HH:MM") from exc
        if hour < 0 or hour > 23 or minute < 0 or minute > 59:
            raise ValueError("daily_time must use HH:MM")
        return hour, minute

    def _timezone(self, name: str) -> ZoneInfo:
        try:
            return ZoneInfo(name or "Asia/Shanghai")
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Unsupported timezone: {name}") from exc


def success_rate(total: int, failed: int) -> float:
    if total <= 0:
        return 100.0
    successful = max(total - min(failed, total), 0)
    return round((successful / total) * 100, 1)


def job_duration_seconds(job: Optional[JobRead]) -> Optional[float]:
    if not job or not job.started_at or not job.finished_at:
        return None
    return round(max((job.finished_at - job.started_at).total_seconds(), 0), 3)


def summarize_job_result(result: Optional[dict]) -> dict[str, int]:
    if not isinstance(result, dict):
        return {}
    keys = (
        "total",
        "total_fetched",
        "total_ingested",
        "ingested",
        "duplicates",
        "failed",
        "updated",
        "archived",
        "indexed",
        "scanned",
        "valid",
        "needs_render",
        "needs_review",
        "invalid_source_url",
    )
    summary: dict[str, int] = {}
    for key in keys:
        value = result.get(key)
        if isinstance(value, bool):
            continue
        if isinstance(value, (int, float)):
            summary[key] = int(value)
    items = result.get("items")
    if isinstance(items, list):
        summary.setdefault("items", len(items))
    return summary
