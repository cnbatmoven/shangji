import argparse
import asyncio
import logging
import signal

from app.core.database import engine
from app.core.redis import get_redis
from app.services.job_runner import run_job
from app.services.job_service import JobService


logger = logging.getLogger(__name__)


async def worker(poll_seconds: int) -> None:
    service = JobService()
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

    logger.info("job worker started: poll_seconds=%s", poll_seconds)
    while not stop.is_set():
        try:
            job_id = await service.pop_next_job_id(timeout_seconds=poll_seconds)
        except Exception:
            logger.exception("job queue polling failed")
            try:
                await asyncio.wait_for(stop.wait(), timeout=max(poll_seconds, 1))
            except asyncio.TimeoutError:
                pass
            continue
        if job_id:
            logger.info("job picked: id=%s", job_id)
            try:
                await run_job(job_id)
            except Exception:
                logger.exception("job execution crashed before failure state was persisted: id=%s", job_id)
            job = await service.get(job_id)
            logger.info(
                "job completed: id=%s status=%s error=%s",
                job_id,
                job.status if job else "missing",
                job.error if job else "",
            )

    logger.info("job worker stopping")
    await get_redis().aclose()
    await engine.dispose()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Run Redis-backed tender platform job worker")
    parser.add_argument("--poll-seconds", type=int, default=5)
    args = parser.parse_args()
    asyncio.run(worker(args.poll_seconds))


if __name__ == "__main__":
    main()
