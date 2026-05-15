import json
from datetime import timedelta

import pytest

from app.services import scheduler_runtime


class FakeRedis:
    def __init__(self, value=None, *, fail=False):
        self.value = value
        self.fail = fail
        self.saved = {}

    async def get(self, key):
        if self.fail:
            raise RuntimeError("redis unavailable")
        return self.value

    async def set(self, key, value, ex=None):
        self.saved[key] = (value, ex)


@pytest.mark.asyncio
async def test_scheduler_worker_status_is_stale_without_heartbeat():
    status = await scheduler_runtime.get_scheduler_worker_status(redis=FakeRedis())

    assert status.status == "stale"
    assert status.is_stale is True


@pytest.mark.asyncio
async def test_scheduler_worker_status_reports_recent_ok_heartbeat():
    payload = {
        "worker_id": "worker-1",
        "status": "ok",
        "last_heartbeat_at": scheduler_runtime.utc_now().isoformat(),
        "last_tick_created": 2,
        "last_tick_retried": 1,
        "last_tick_refreshed": 3,
    }

    status = await scheduler_runtime.get_scheduler_worker_status(redis=FakeRedis(json.dumps(payload)))

    assert status.status == "ok"
    assert status.is_stale is False
    assert status.worker_id == "worker-1"
    assert status.last_tick_created == 2
    assert status.last_tick_retried == 1
    assert status.last_tick_refreshed == 3


@pytest.mark.asyncio
async def test_scheduler_worker_status_marks_old_heartbeat_stale():
    payload = {
        "worker_id": "worker-1",
        "status": "ok",
        "last_heartbeat_at": (scheduler_runtime.utc_now() - timedelta(minutes=10)).isoformat(),
    }

    status = await scheduler_runtime.get_scheduler_worker_status(redis=FakeRedis(json.dumps(payload)))

    assert status.status == "stale"
    assert status.is_stale is True


@pytest.mark.asyncio
async def test_scheduler_worker_status_handles_redis_errors():
    status = await scheduler_runtime.get_scheduler_worker_status(redis=FakeRedis(fail=True))

    assert status.status == "unknown"
    assert status.is_stale is True
    assert "redis unavailable" in (status.error_message or "")
