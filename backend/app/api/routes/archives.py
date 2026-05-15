from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import String, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import db_session
from app.models.tender_archive import TenderArchive
from app.schemas.archive import TenderArchiveRead
from app.schemas.common import Page

router = APIRouter()


@router.get("/tenders", response_model=Page[TenderArchiveRead])
async def list_archived_tenders(
    q: Optional[str] = Query(default=None),
    region_name: Optional[str] = Query(default=None),
    announcement_type: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=1000),
    db: AsyncSession = Depends(db_session),
) -> Page[TenderArchiveRead]:
    stmt = select(TenderArchive)
    count_stmt = select(func.count(TenderArchive.id))

    filters = []
    if q:
        pattern = f"%{q}%"
        filters.append(
            or_(
                TenderArchive.title.ilike(pattern),
                TenderArchive.buyer_name.ilike(pattern),
                TenderArchive.agency_name.ilike(pattern),
                TenderArchive.text_excerpt.ilike(pattern),
                TenderArchive.keywords.cast(String).ilike(pattern),
                TenderArchive.industry_tags.cast(String).ilike(pattern),
            )
        )
    if region_name:
        filters.append(TenderArchive.region_name == region_name)
    if announcement_type:
        filters.append(TenderArchive.announcement_type == announcement_type)
    if category:
        pattern = f"%{category}%"
        filters.append(
            or_(
                TenderArchive.business_category == category,
                TenderArchive.business_category.ilike(pattern),
                TenderArchive.industry_tags.cast(String).ilike(pattern),
                TenderArchive.keywords.cast(String).ilike(pattern),
                TenderArchive.title.ilike(pattern),
                TenderArchive.text_excerpt.ilike(pattern),
            )
        )

    for item in filters:
        stmt = stmt.where(item)
        count_stmt = count_stmt.where(item)

    offset = max(page - 1, 0) * page_size
    stmt = (
        stmt.order_by(
            TenderArchive.publish_time.desc().nullslast(),
            TenderArchive.archived_at.desc(),
        )
        .offset(offset)
        .limit(page_size)
    )
    items_result = await db.execute(stmt)
    total_result = await db.execute(count_stmt)
    return Page(
        items=list(items_result.scalars().all()),
        total=int(total_result.scalar_one()),
        page=page,
        page_size=page_size,
    )


@router.get("/tenders/{archive_id}", response_model=TenderArchiveRead)
async def get_archived_tender(archive_id: str, db: AsyncSession = Depends(db_session)) -> TenderArchiveRead:
    result = await db.execute(select(TenderArchive).where(TenderArchive.id == archive_id))
    archived = result.scalar_one_or_none()
    if archived is None:
        raise HTTPException(status_code=404, detail="Archived tender not found")
    return archived
