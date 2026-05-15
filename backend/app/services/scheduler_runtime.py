import json
from datetime import datetime, timedelta, timezone
from typing import Optional

from redis.asyncio import Redis

from app.core.redis import get_redis
from app.schemas.schedule import SchedulerTickResponse, SchedulerWorkerStatus


SCHEDULER_HEARTBEAT_KEY = "tender:scheduler:heartbeat"
SCHEDULER_HEARTBEAT_TTL_SECONDS = 60 * 10
SCHEDULER_STALE_AFTER_SECONDS = 60 * 3


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


async def record_scheduler_heartbeat(
    *,
    worker_id: str,
    status: str,
    result: Optional[SchedulerTickResponse] = None,
    error_message: Optional[str] = None,
    redis: Optional[Redis] = None,
) -> None:
    client = redis or get_redis()
    payload = {
        "worker_id": worker_id,
        "status": status,
        "last_heartbeat_at": utc_now().isoformat(),
        "last_tick_created": len(result.created_jobs) if result else 0,
        "last_tick_retried": len(result.retried_jobs) if result else 0,
        "last_tick_refreshed": result.refreshed if result else 0,
        "error_message": _clip(error_message),
    }
    await client.set(
        SCHEDULER_HEARTBEAT_KEY,
        json.dumps(payload, ensure_ascii=False),
        ex=SCHEDULER_HEARTBEAT_TTL_SECONDS,
    )


async def get_scheduler_worker_status(
    *,
    stale_after_seconds: int = SCHEDULER_STALE_AFTER_SECONDS,
    redis: Optional[Redis] = None,
) -> SchedulerWorkerStatus:
    client = redis or get_redis()
    try:
        value = await client.get(SCHEDULER_HEARTBEAT_KEY)
    except Exception as exc:
        return SchedulerWorkerStatus(
            status="unknown",
            is_stale=True,
            stale_after_seconds=stale_after_seconds,
            error_message=_clip(str(exc)),
            message="调度 worker 状态不可用，请检查 Redis 连接。",
        )
    if not value:
        return SchedulerWorkerStatus(
            status="stale",
            is_stale=True,
            stale_after_seconds=stale_after_seconds,
            message="调度 worker 尚未上报心跳，请确认 scheduler 服务已启动。",
        )

    try:
        payload = json.loads(_decode(value))
    except (TypeError, ValueError) as exc:
        return SchedulerWorkerStatus(
            status="unknown",
            is_stale=True,
            stale_after_seconds=stale_after_seconds,
            error_message=_clip(str(exc)),
            message="调度 worker 心跳格式异常，请重新启动 scheduler 服务。",
        )

    heartbeat_at = _parse_datetime(payload.get("last_heartbeat_at"))
    is_stale = heartbeat_at is None or utc_now() - heartbeat_at > timedelta(seconds=stale_after_seconds)
    raw_status = str(payload.get("status") or "unknown")
    status = "stale" if is_stale else raw_status
    if status not in {"ok", "failed", "stale", "unknown"}:
        status = "unknown"

    return SchedulerWorkerStatus(
        status=status,
        is_stale=is_stale,
        stale_after_seconds=stale_after_seconds,
        worker_id=payload.get("worker_id"),
        last_heartbeat_at=heartbeat_at,
        last_tick_created=int(payload.get("last_tick_created") or 0),
        last_tick_retried=int(payload.get("last_tick_retried") or 0),
        last_tick_refreshed=int(payload.get("last_tick_refreshed") or 0),
        error_message=payload.get("error_message"),
        message=_status_message(status),
    )


def _status_message(status: str) -> str:
    if status == "ok":
        return "调度 worker 正常上报心跳。"
    if status == "failed":
        return "调度 worker 最近一次扫描失败，请查看服务日志。"
    if status == "stale":
        return "调度 worker 心跳过期，请确认 scheduler 服务是否仍在运行。"
    return "调度 worker 状态未知，请检查部署配置。"


def _parse_datetime(value: object) -> Optional[datetime]:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _decode(value: object) -> str:
    return value.decode("utf-8") if isinstance(value, bytes) else str(value)


def _clip(value: Optional[str], limit: int = 500) -> Optional[str]:
    if not value:
        return None
    return value[:limit]
