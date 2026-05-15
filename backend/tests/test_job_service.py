from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.schemas.job import JobRead
from app.services import job_service as job_service_module
from app.services.job_service import JobService


class FakeRedis:
    def __init__(self):
        self.values = {}
        self.lists = {}

    async def set(self, key, value, ex=None):
        self.values[key] = value

    async def get(self, key):
        return self.values.get(key)

    async def lpush(self, key, value):
        self.lists.setdefault(key, []).insert(0, value)

    async def ltrim(self, key, start, stop):
        self.lists[key] = self.lists.get(key, [])[start : stop + 1]

    async def rpush(self, key, value):
        self.lists.setdefault(key, []).append(value)

    async def lrange(self, key, start, stop):
        return self.lists.get(key, [])[start : stop + 1]


class FakeHistoryStore:
    def __init__(self):
        self.values = {}

    async def save(self, job):
        self.values[job.id] = job

    async def get(self, job_id):
        return self.values.get(job_id)

    async def list_recent(self, limit):
        return sorted(self.values.values(), key=lambda item: item.created_at, reverse=True)[:limit]


class FailingHistoryStore:
    async def save(self, job):
        raise RuntimeError("history database down")

    async def get(self, job_id):
        raise RuntimeError("history database down")

    async def list_recent(self, limit):
        raise RuntimeError("history database down")


@pytest.mark.asyncio
async def test_get_marks_stale_pending_job_failed(monkeypatch):
    fake_redis = FakeRedis()
    monkeypatch.setattr(job_service_module, "get_redis", lambda: fake_redis)
    monkeypatch.setattr(
        job_service_module,
        "get_settings",
        lambda: SimpleNamespace(job_stale_after_minutes=60),
    )

    service = JobService()
    now = datetime.now(timezone.utc)
    stale_job = JobRead(
        id="job-stale",
        kind="collector",
        status="pending",
        source="public",
        pages=1,
        limit=20,
        created_at=now - timedelta(hours=3),
        updated_at=now - timedelta(hours=3),
    )
    await fake_redis.set(service._key(stale_job.id), stale_job.model_dump_json())

    loaded = await service.get(stale_job.id)

    assert loaded is not None
    assert loaded.status == "failed"
    assert loaded.finished_at is not None
    assert "worker" in (loaded.error or "")


@pytest.mark.asyncio
async def test_get_keeps_fresh_running_job(monkeypatch):
    fake_redis = FakeRedis()
    monkeypatch.setattr(job_service_module, "get_redis", lambda: fake_redis)
    monkeypatch.setattr(
        job_service_module,
        "get_settings",
        lambda: SimpleNamespace(job_stale_after_minutes=60),
    )

    service = JobService()
    now = datetime.now(timezone.utc)
    fresh_job = JobRead(
        id="job-fresh",
        kind="collector",
        status="running",
        source="public",
        pages=1,
        limit=20,
        created_at=now - timedelta(minutes=10),
        updated_at=now - timedelta(minutes=10),
        started_at=now - timedelta(minutes=10),
    )
    await fake_redis.set(service._key(fresh_job.id), fresh_job.model_dump_json())

    loaded = await service.get(fresh_job.id)

    assert loaded is not None
    assert loaded.status == "running"
    assert loaded.error is None


@pytest.mark.asyncio
async def test_get_falls_back_to_persistent_history_when_redis_entry_expires(monkeypatch):
    fake_redis = FakeRedis()
    history = FakeHistoryStore()
    monkeypatch.setattr(job_service_module, "get_redis", lambda: fake_redis)
    monkeypatch.setattr(
        job_service_module,
        "get_settings",
        lambda: SimpleNamespace(job_stale_after_minutes=60, job_history_enabled=True),
    )

    service = JobService(history_store=history)
    now = datetime.now(timezone.utc)
    historical_job = JobRead(
        id="job-history",
        kind="collector",
        status="success",
        source="public",
        pages=1,
        limit=20,
        result={"ingested": 1},
        created_at=now,
        updated_at=now,
        finished_at=now,
    )
    await history.save(historical_job)

    loaded = await service.get(historical_job.id)

    assert loaded is not None
    assert loaded.id == historical_job.id
    assert loaded.status == "success"
    assert loaded.result == {"ingested": 1}


@pytest.mark.asyncio
async def test_list_recent_merges_redis_and_history(monkeypatch):
    fake_redis = FakeRedis()
    history = FakeHistoryStore()
    monkeypatch.setattr(job_service_module, "get_redis", lambda: fake_redis)
    monkeypatch.setattr(
        job_service_module,
        "get_settings",
        lambda: SimpleNamespace(job_stale_after_minutes=60, job_history_enabled=True),
    )
    service = JobService(history_store=history)
    now = datetime.now(timezone.utc)
    redis_job = JobRead(
        id="job-redis",
        kind="collector",
        status="pending",
        source="public",
        pages=1,
        limit=20,
        created_at=now,
        updated_at=now,
    )
    history_job = JobRead(
        id="job-history",
        kind="wechat_mp",
        status="success",
        pages=1,
        limit=20,
        created_at=now - timedelta(minutes=1),
        updated_at=now - timedelta(minutes=1),
        finished_at=now - timedelta(minutes=1),
    )
    await fake_redis.set(service._key(redis_job.id), redis_job.model_dump_json())
    await fake_redis.lpush(job_service_module.RECENT_JOBS_KEY, redis_job.id)
    await history.save(redis_job)
    await history.save(history_job)

    jobs = await service.list_recent(limit=2)

    assert [job.id for job in jobs] == ["job-redis", "job-history"]


@pytest.mark.asyncio
async def test_job_history_failures_are_logged(monkeypatch, caplog):
    fake_redis = FakeRedis()
    monkeypatch.setattr(job_service_module, "get_redis", lambda: fake_redis)
    monkeypatch.setattr(
        job_service_module,
        "get_settings",
        lambda: SimpleNamespace(job_stale_after_minutes=60, job_history_enabled=True),
    )
    service = JobService(history_store=FailingHistoryStore())

    with caplog.at_level("WARNING", logger="app.services.job_service"):
        await service.create(
            job_service_module.JobCreate(kind="collector", source="public", pages=1, limit=20)
        )
        loaded = await service.get("missing-job")
        recent = await service.list_recent(limit=2)

    assert loaded is None
    assert len(recent) == 1
    assert "job history save failed" in caplog.text
    assert "job history load failed" in caplog.text
    assert "job history list failed" in caplog.text
