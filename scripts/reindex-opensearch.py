import asyncio
import sys
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

from app.core.database import AsyncSessionLocal  # noqa: E402
from app.models.tender import Tender  # noqa: E402
from app.services.search import index_tender  # noqa: E402


async def main() -> None:
    indexed = 0
    async with AsyncSessionLocal() as db:
        result = await db.stream_scalars(select(Tender).order_by(Tender.created_at.asc()))
        async for tender in result:
            await index_tender(tender)
            indexed += 1
            if indexed % 100 == 0:
                print(f"indexed {indexed}")
    print(f"indexed {indexed}")


if __name__ == "__main__":
    asyncio.run(main())
