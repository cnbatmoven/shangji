import argparse
import asyncio
import logging
import signal
from typing import Optional
from uuid import uuid4

from app.core.database import AsyncSessionLocal, engine
from app.core.redis import get_redis
from app.schemas.schedule import SchedulerTickResponse
from app.services.scheduler_runtime import record_scheduler_heartbeat
from app.services.schedule_service import ScheduleService


LOCK_KEY = "tender:scheduler:lock"
logger = logging.getLogger(__name__)


def _decode(value: object) -> str:
    return value.decode("utf-8") if isinstance(value, bytes) else str(value)


async def run_once(lock_seconds: int = 120) -> Optional[SchedulerTickResponse]:
    redis = get_redis()
    token = str(uuid4())
    locked = await redis.set(LOCK_KEY, token, ex=lock_seconds, nx=True)
    if not locked:
        logger.info("scheduler tick skipped: another scheduler owns the lock")
        return None
    try:
        try:
            async with AsyncSessionLocal() as db:
                result = await ScheduleService(db).tick()
        except Exception as exc:
            await record_scheduler_heartbeat(
                worker_id=token,
                status="failed",
                error_message=str(exc),
                redis=redis,
            )
            raise
        await record_scheduler_heartbeat(worker_id=token, status="ok", result=result, redis=redis)
        logger.info(
            "scheduler tick completed: created=%s retried=%s refreshed=%s",
            len(result.created_jobs),
            len(result.retried_jobs),
            result.refreshed,
        )
        return result
    finally:
        try:
            current = await redis.get(LOCK_KEY)
            if current is not None and _decode(current) == token:
                await redis.delete(LOCK_KEY)
        except Exception:
            logger.exception("scheduler lock release failed")


async def worker(interval: int) -> None:
    stop = asyncio.Event()

    def request_stop() -> None:
        stop.set()

    loop = asyncio.get_running_loop()
    for signame in ("SIGINT", "SIGTERM"):
        signum = getattr(signal, signame, None)
        if signum is not None:
            try:
                loop.add_signal_handler(signum, request_stop)
            except NotImplementedError:
                pass

    logger.info("scheduler worker started: interval=%s", interval)
    while not stop.is_set():
        try:
            await run_once(lock_seconds=max(interval * 2, 120))
        except Exception:
            logger.exception("scheduler tick failed")
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval)
        except asyncio.TimeoutError:
            pass

    logger.info("scheduler worker stopping")
    await get_redis().aclose()
    await engine.dispose()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Run scheduled tender jobs")
    parser.add_argument("--once", action="store_true", help="Run one scheduler tick and exit")
    parser.add_argument("--interval", type=int, default=60, help="Loop interval in seconds")
    args = parser.parse_args()

    if args.once:
        async def once() -> None:
            try:
                await run_once()
            finally:
                await get_redis().aclose()
                await engine.dispose()

        asyncio.run(once())
        return

    asyncio.run(worker(args.interval))


if __name__ == "__main__":
    main()
