from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import db_session
from app.repositories.tender_repository import TenderRepository
from app.schemas.common import Page
from app.schemas.tender import TenderCreate, TenderDetailRead, TenderRead
from app.services.tender_service import TenderService

router = APIRouter()


@router.get("", response_model=Page[TenderRead])
async def list_tenders(
    q: str = Query(default=None),
    region_name: str = Query(default=None),
    announcement_type: str = Query(default=None),
    source_type: str = Query(default=None),
    brand: str = Query(default=None),
    category: str = Query(default=None),
    scope: str = Query(default="useful"),
    favorite_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=1000),
    db: AsyncSession = Depends(db_session),
) -> Page[TenderRead]:
    items, total = await TenderRepository(db).list(
        q=q,
        region_name=region_name,
        announcement_type=announcement_type,
        source_type=source_type,
        brand=brand,
        category=category,
        scope=scope,
        favorite_only=favorite_only,
        page=page,
        page_size=page_size,
    )
    return Page(items=items, total=total, page=page, page_size=page_size)


@router.post("", response_model=TenderRead, status_code=status.HTTP_201_CREATED)
async def ingest_tender(payload: TenderCreate, db: AsyncSession = Depends(db_session)) -> TenderRead:
    return await TenderService(db).ingest(payload)


@router.get("/{tender_id}", response_model=TenderDetailRead)
async def get_tender(tender_id: str, db: AsyncSession = Depends(db_session)) -> TenderDetailRead:
    tender = await TenderRepository(db).get_detail(tender_id)
    if tender is None:
        raise HTTPException(status_code=404, detail="Tender not found")
    return tender


@router.post("/{tender_id}/favorite", response_model=TenderRead)
async def favorite_tender(tender_id: str, db: AsyncSession = Depends(db_session)) -> TenderRead:
    repository = TenderRepository(db)
    try:
        await repository.favorite(tender_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Tender not found") from exc
    tender = await repository.get(tender_id)
    if tender is None:
        raise HTTPException(status_code=404, detail="Tender not found")
    return tender


@router.delete("/{tender_id}/favorite", response_model=TenderRead)
async def unfavorite_tender(tender_id: str, db: AsyncSession = Depends(db_session)) -> TenderRead:
    repository = TenderRepository(db)
    tender = await repository.get(tender_id)
    if tender is None:
        raise HTTPException(status_code=404, detail="Tender not found")
    await repository.unfavorite(tender_id)
    tender = await repository.get(tender_id)
    if tender is None:
        raise HTTPException(status_code=404, detail="Tender not found")
    return tender
