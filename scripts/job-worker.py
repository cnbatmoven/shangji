import argparse
import asyncio
import logging
import sys
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.job_runner import run_job  # noqa: E402
from app.services.job_service import JobService  # noqa: E402


logger = logging.getLogger(__name__)


async def worker(poll_seconds: int) -> None:
    service = JobService()
    logger.info("job worker started: poll_seconds=%s", poll_seconds)
    while True:
        try:
            job_id = await service.pop_next_job_id(timeout_seconds=poll_seconds)
        except Exception:
            logger.exception("job queue polling failed")
            await asyncio.sleep(max(poll_seconds, 1))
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


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Run Redis-backed tender platform job worker")
    parser.add_argument("--poll-seconds", type=int, default=5)
    args = parser.parse_args()
    asyncio.run(worker(args.poll_seconds))


if __name__ == "__main__":
    main()
