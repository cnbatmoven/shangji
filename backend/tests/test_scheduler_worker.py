import json
from types import SimpleNamespace

import pytest

from app.workers import scheduler_worker
from app.services.scheduler_runtime import SCHEDULER_HEARTBEAT_KEY


class FakeRedis:
    def __init__(self, *, return_bytes: bool = False):
        self.return_bytes = return_bytes
        self.values = {}
        self.deleted = []

    async def set(self, key, value, ex=None, nx=False):
        if nx and key in self.values:
            return False
        self.values[key] = value
        return True

    async def get(self, key):
        value = self.values.get(key)
        if value is not None and self.return_bytes:
            return value.encode("utf-8")
        return value

    async def delete(self, key):
        self.deleted.append(key)
        self.values.pop(key, None)


class FakeSessionContext:
    async def __aenter__(self):
        return object()

    async def __aexit__(self, exc_type, exc, traceback):
        return False


@pytest.mark.asyncio
async def test_scheduler_run_once_releases_lock_when_redis_returns_bytes(monkeypatch):
    fake_redis = FakeRedis(return_bytes=True)
    tick_calls = []

    class FakeScheduleService:
        def __init__(self, _db):
            pass

        async def tick(self):
            tick_calls.append(True)
            return SimpleNamespace(created_jobs=[], retried_jobs=[], refreshed=0)

    monkeypatch.setattr(scheduler_worker, "get_redis", lambda: fake_redis)
    monkeypatch.setattr(scheduler_worker, "AsyncSessionLocal", lambda: FakeSessionContext())
    monkeypatch.setattr(scheduler_worker, "ScheduleService", FakeScheduleService)

    result = await scheduler_worker.run_once(lock_seconds=30)

    assert result is not None
    assert tick_calls == [True]
    assert fake_redis.deleted == [scheduler_worker.LOCK_KEY]
    assert scheduler_worker.LOCK_KEY not in fake_redis.values
    heartbeat = json.loads(fake_redis.values[SCHEDULER_HEARTBEAT_KEY])
    assert heartbeat["status"] == "ok"
    assert heartbeat["last_tick_created"] == 0


@pytest.mark.asyncio
async def test_scheduler_run_once_skips_when_lock_is_held(monkeypatch):
    fake_redis = FakeRedis()
    fake_redis.values[scheduler_worker.LOCK_KEY] = "other-worker"

    class UnexpectedScheduleService:
        def __init__(self, _db):
            raise AssertionError("tick should not start while locked")

    monkeypatch.setattr(scheduler_worker, "get_redis", lambda: fake_redis)
    monkeypatch.setattr(scheduler_worker, "ScheduleService", UnexpectedScheduleService)

    result = await scheduler_worker.run_once(lock_seconds=30)

    assert result is None
    assert fake_redis.values[scheduler_worker.LOCK_KEY] == "other-worker"


@pytest.mark.asyncio
async def test_scheduler_run_once_records_failed_heartbeat(monkeypatch):
    fake_redis = FakeRedis()

    class FailingScheduleService:
        def __init__(self, _db):
            pass

        async def tick(self):
            raise RuntimeError("scheduler database unavailable")

    monkeypatch.setattr(scheduler_worker, "get_redis", lambda: fake_redis)
    monkeypatch.setattr(scheduler_worker, "AsyncSessionLocal", lambda: FakeSessionContext())
    monkeypatch.setattr(scheduler_worker, "ScheduleService", FailingScheduleService)

    with pytest.raises(RuntimeError):
        await scheduler_worker.run_once(lock_seconds=30)

    heartbeat = json.loads(fake_redis.values[SCHEDULER_HEARTBEAT_KEY])
    assert heartbeat["status"] == "failed"
    assert "scheduler database unavailable" in heartbeat["error_message"]
    assert fake_redis.deleted == [scheduler_worker.LOCK_KEY]
