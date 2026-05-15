import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Protocol, Union
from uuid import uuid4

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.core.redis import get_redis
from app.models.job_record import JobRecord
from app.schemas.job import JobCreate, JobRead, JobStatus


JOB_KEY_PREFIX = "tender:jobs"
RECENT_JOBS_KEY = "tender:jobs:recent"
QUEUE_KEY = "tender:jobs:queue"
JOB_TTL_SECONDS = 60 * 60 * 24 * 7
logger = logging.getLogger(__name__)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class JobHistoryStore(Protocol):
    async def save(self, job: JobRead) -> None:
        ...

    async def get(self, job_id: str) -> Optional[JobRead]:
        ...

    async def list_recent(self, limit: int) -> List[JobRead]:
        ...


class PostgresJobHistoryStore:
    async def save(self, job: JobRead) -> None:
        payload = json.loads(job.model_dump_json())
        async with AsyncSessionLocal() as db:
            record = await db.get(JobRecord, job.id)
            if record is None:
                record = JobRecord(id=job.id)
                db.add(record)
            record.kind = job.kind
            record.status = job.status
            record.source = job.source
            record.pages = job.pages
            record.limit = job.limit
            record.params = payload.get("params") or {}
            record.result = payload.get("result")
            record.error = job.error
            record.job_created_at = job.created_at
            record.job_updated_at = job.updated_at
            record.started_at = job.started_at
            record.finished_at = job.finished_at
            await db.commit()

    async def get(self, job_id: str) -> Optional[JobRead]:
        async with AsyncSessionLocal() as db:
            record = await db.get(JobRecord, job_id)
            if record is None:
                return None
            return self._to_job(record)

    async def list_recent(self, limit: int) -> List[JobRead]:
        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(JobRecord).order_by(JobRecord.job_created_at.desc()).limit(max(limit, 0))
            )
            return [self._to_job(record) for record in result.scalars().all()]

    def _to_job(self, record: JobRecord) -> JobRead:
        return JobRead(
            id=record.id,
            kind=record.kind,
            status=record.status,
            source=record.source,
            pages=record.pages,
            limit=record.limit,
            params=record.params or {},
            result=record.result,
            error=record.error,
            created_at=record.job_created_at,
            updated_at=record.job_updated_at,
            started_at=record.started_at,
            finished_at=record.finished_at,
        )


class JobService:
    def __init__(self, history_store: Optional[JobHistoryStore] = None) -> None:
        self.settings = get_settings()
        if history_store is not None:
            self.history_store = history_store
        elif getattr(self.settings, "job_history_enabled", False):
            self.history_store = PostgresJobHistoryStore()
        else:
            self.history_store = None

    async def create(self, payload: JobCreate) -> JobRead:
        if payload.kind == "collector" and not payload.source:
            raise ValueError("collector job requires source")

        now = utc_now()
        job = JobRead(
            id=str(uuid4()),
            kind=payload.kind,
            status="pending",
            source=payload.source,
            pages=payload.pages,
            limit=payload.limit,
            params=payload.params,
            created_at=now,
            updated_at=now,
        )
        redis = get_redis()
        await redis.set(self._key(job.id), self._dumps(job), ex=JOB_TTL_SECONDS)
        await redis.lpush(RECENT_JOBS_KEY, job.id)
        await redis.ltrim(RECENT_JOBS_KEY, 0, 99)
        await redis.rpush(QUEUE_KEY, job.id)
        await self._save_history(job)
        return job

    async def get(self, job_id: str) -> Optional[JobRead]:
        value = await get_redis().get(self._key(job_id))
        if value:
            return await self.mark_stale_if_needed(self._loads(value))
        return await self._load_history(job_id)

    async def list_recent(self, limit: int = 20) -> List[JobRead]:
        ids = await get_redis().lrange(RECENT_JOBS_KEY, 0, max(limit - 1, 0))
        jobs: List[JobRead] = []
        seen: set[str] = set()
        for job_id in ids:
            normalized_id = self._decode(job_id)
            job = await self.get(normalized_id)
            if job:
                seen.add(job.id)
                jobs.append(job)
        if len(jobs) < limit and self.history_store is not None:
            for job in await self._list_history(limit):
                if job.id not in seen:
                    jobs.append(job)
                if len(jobs) >= limit:
                    break
        return jobs

    async def retry(self, job_id: str) -> JobRead:
        job = await self._require(job_id)
        return await self.create(
            JobCreate(
                kind=job.kind,
                source=job.source,
                pages=job.pages,
                limit=job.limit,
                params=job.params,
            )
        )

    async def mark_running(self, job_id: str) -> JobRead:
        job = await self._require(job_id)
        if job.status != "pending":
            raise ValueError(f"Job {job_id} is already {job.status}")
        now = utc_now()
        job.status = "running"
        job.started_at = now
        job.updated_at = now
        await self._save(job)
        return job

    async def finish(self, job_id: str, status: JobStatus, result: Dict[str, Any]) -> JobRead:
        job = await self._require(job_id)
        now = utc_now()
        job.status = status
        job.result = result
        job.error = None
        job.finished_at = now
        job.updated_at = now
        await self._save(job)
        return job

    async def fail(self, job_id: str, error: str) -> JobRead:
        job = await self._require(job_id)
        now = utc_now()
        job.status = "failed"
        job.error = error
        job.finished_at = now
        job.updated_at = now
        await self._save(job)
        return job

    async def pop_next_job_id(self, timeout_seconds: int = 5) -> Optional[str]:
        item = await get_redis().blpop(QUEUE_KEY, timeout=timeout_seconds)
        return self._decode(item[1]) if item else None

    async def mark_stale_if_needed(self, job: JobRead) -> JobRead:
        if job.status not in {"pending", "running"}:
            return job
        stale_after = max(int(self.settings.job_stale_after_minutes), 1)
        anchor = job.started_at or job.updated_at or job.created_at
        if utc_now() - anchor < timedelta(minutes=stale_after):
            return job
        job.status = "failed"
        job.error = f"Job exceeded {stale_after} minutes without updates; verify the worker is running and retry."
        job.finished_at = utc_now()
        job.updated_at = job.finished_at
        await self._save(job)
        return job

    async def _require(self, job_id: str) -> JobRead:
        job = await self.get(job_id)
        if not job:
            raise KeyError(f"Job not found: {job_id}")
        return job

    async def _save(self, job: JobRead) -> None:
        await get_redis().set(self._key(job.id), self._dumps(job), ex=JOB_TTL_SECONDS)
        await self._save_history(job)

    async def _save_history(self, job: JobRead) -> None:
        if self.history_store is None:
            return
        try:
            await self.history_store.save(job)
        except Exception:
            logger.warning("job history save failed: job_id=%s", job.id, exc_info=True)
            return

    async def _load_history(self, job_id: str) -> Optional[JobRead]:
        if self.history_store is None:
            return None
        try:
            return await self.history_store.get(job_id)
        except Exception:
            logger.warning("job history load failed: job_id=%s", job_id, exc_info=True)
            return None

    async def _list_history(self, limit: int) -> List[JobRead]:
        if self.history_store is None:
            return []
        try:
            return await self.history_store.list_recent(limit)
        except Exception:
            logger.warning("job history list failed: limit=%s", limit, exc_info=True)
            return []

    def _key(self, job_id: str) -> str:
        return f"{JOB_KEY_PREFIX}:{job_id}"

    def _dumps(self, job: JobRead) -> str:
        return job.model_dump_json()

    def _loads(self, value: Union[str, bytes]) -> JobRead:
        return JobRead(**json.loads(self._decode(value)))

    def _decode(self, value: Union[str, bytes]) -> str:
        return value.decode("utf-8") if isinstance(value, bytes) else str(value)
