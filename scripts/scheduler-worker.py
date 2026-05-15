import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path
from uuid import uuid4


ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
VENV_PYTHON = BACKEND_DIR / ".venv" / "Scripts" / "python.exe"
if VENV_PYTHON.exists() and Path(sys.executable).resolve() != VENV_PYTHON.resolve():
    os.execv(str(VENV_PYTHON), [str(VENV_PYTHON), str(Path(__file__).resolve()), *sys.argv[1:]])

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import AsyncSessionLocal, engine  # noqa: E402
from app.core.redis import get_redis  # noqa: E402
from app.services.schedule_service import ScheduleService  # noqa: E402


LOCK_KEY = "tender:scheduler:lock"
logger = logging.getLogger(__name__)


def decode(value: object) -> str:
    return value.decode("utf-8") if isinstance(value, bytes) else str(value)


async def run_once(lock_seconds: int = 120) -> None:
    redis = get_redis()
    token = str(uuid4())
    locked = await redis.set(LOCK_KEY, token, ex=lock_seconds, nx=True)
    if not locked:
        logger.info("scheduler tick skipped: another scheduler owns the lock")
        return
    try:
        async with AsyncSessionLocal() as db:
            result = await ScheduleService(db).tick()
        logger.info(
            "scheduler tick completed: created=%s retried=%s refreshed=%s",
            len(result.created_jobs),
            len(result.retried_jobs),
            result.refreshed,
        )
    finally:
        current = await redis.get(LOCK_KEY)
        if current is not None and decode(current) == token:
            await redis.delete(LOCK_KEY)


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Run scheduled tender jobs")
    parser.add_argument("--once", action="store_true", help="Run one scheduler tick and exit")
    parser.add_argument("--interval", type=int, default=60, help="Loop interval in seconds")
    args = parser.parse_args()

    if args.once:
        try:
            await run_once()
        finally:
            await get_redis().aclose()
            await engine.dispose()
        return

    while True:
        try:
            await run_once(lock_seconds=max(args.interval * 2, 120))
        except Exception:
            logger.exception("scheduler tick failed")
        await asyncio.sleep(args.interval)


if __name__ == "__main__":
    asyncio.run(main())
