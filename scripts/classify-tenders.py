import argparse
import asyncio
import sys
from pathlib import Path
from typing import Optional


ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from sqlalchemy import select  # noqa: E402

from app.core.database import AsyncSessionLocal  # noqa: E402
from app.models.tender import Tender  # noqa: E402
from app.services.business_category import classify_tender_business_category  # noqa: E402
from app.services.search import index_tender  # noqa: E402


async def classify_existing(
    limit: Optional[int],
    force: bool,
    dry_run: bool,
    index: bool,
    only_low_confidence: bool,
) -> None:
    processed = 0
    updated = 0
    async with AsyncSessionLocal() as db:
        stmt = select(Tender).order_by(Tender.created_at.asc())
        if only_low_confidence:
            stmt = stmt.where(Tender.category_confidence < 0.78, Tender.category_source != "llm")
        elif not force:
            stmt = stmt.where(Tender.business_category.is_(None))
        if limit:
            stmt = stmt.limit(limit)

        result = await db.stream_scalars(stmt)
        async for tender in result:
            prediction = await classify_tender_business_category(tender, tender.normalized_text)
            processed += 1
            print(_console_safe(f"{processed}: {prediction.category} {prediction.confidence:.2f} {tender.title[:80]}"))
            if dry_run:
                continue

            tender.business_category = prediction.category
            tender.category_confidence = prediction.confidence
            tender.category_reason = prediction.reason
            tender.category_source = prediction.source
            tender.category_model = prediction.model
            tender.category_classified_at = prediction.classified_at
            updated += 1

            if updated % 50 == 0:
                await db.commit()
                if index:
                    await _index_recent_batch(db, force=force)
                print(f"committed {updated}")

        if not dry_run:
            await db.commit()
            if index:
                await _index_all_classified(db, force=force, limit=limit)
    print(f"processed {processed}, updated {updated}")


def _console_safe(value: str) -> str:
    encoding = sys.stdout.encoding or "utf-8"
    return value.encode(encoding, errors="replace").decode(encoding, errors="replace")


async def _index_recent_batch(db, force: bool) -> None:
    stmt = select(Tender).where(Tender.business_category.is_not(None)).order_by(Tender.updated_at.desc()).limit(50)
    if not force:
        stmt = stmt.where(Tender.category_source.is_not(None))
    result = await db.scalars(stmt)
    for tender in result:
        await index_tender(tender)


async def _index_all_classified(db, force: bool, limit: Optional[int]) -> None:
    stmt = select(Tender).where(Tender.business_category.is_not(None)).order_by(Tender.created_at.asc())
    if not force:
        stmt = stmt.where(Tender.category_source.is_not(None))
    if limit:
        stmt = stmt.limit(limit)
    result = await db.stream_scalars(stmt)
    indexed = 0
    async for tender in result:
        await index_tender(tender)
        indexed += 1
        if indexed % 100 == 0:
            print(f"indexed {indexed}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Classify existing tenders into backend business categories")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--force", action="store_true", help="reclassify rows that already have a category")
    parser.add_argument("--only-low-confidence", action="store_true", help="only reclassify low-confidence non-LLM rows")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-index", action="store_true")
    args = parser.parse_args()
    asyncio.run(
        classify_existing(
            args.limit,
            args.force,
            args.dry_run,
            not args.no_index,
            args.only_low_confidence,
        )
    )


if __name__ == "__main__":
    main()
