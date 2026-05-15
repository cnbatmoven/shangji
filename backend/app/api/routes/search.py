from datetime import datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import db_session
from app.schemas.search import TenderSearchPage, TenderSearchRead
from app.services.search import search_tenders

router = APIRouter()


@router.get("/tenders", response_model=TenderSearchPage)
async def search_tender_list(
    q: str = Query(default=None),
    region_name: str = Query(default=None),
    announcement_type: str = Query(default=None),
    source_type: str = Query(default=None),
    brand: str = Query(default=None),
    category: str = Query(default=None),
    created_from: Optional[datetime] = Query(default=None),
    created_to: Optional[datetime] = Query(default=None),
    scope: Literal["useful", "all", "raw"] = Query(default="useful"),
    favorite_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=1000),
    db: AsyncSession = Depends(db_session),
) -> TenderSearchPage:
    result = await search_tenders(
        db,
        q=q,
        region_name=region_name,
        announcement_type=announcement_type,
        source_type=source_type,
        brand=brand,
        category=category,
        created_from=created_from,
        created_to=created_to,
        scope=scope,
        favorite_only=favorite_only,
        page=page,
        page_size=page_size,
    )
    return TenderSearchPage(
        items=[
            TenderSearchRead.model_validate(item).model_copy(
                update={"highlight": result.highlights.get(item.id, {})}
            )
            for item in result.items
        ],
        total=result.total,
        page=page,
        page_size=page_size,
        aggregations=result.aggregations,
    )
