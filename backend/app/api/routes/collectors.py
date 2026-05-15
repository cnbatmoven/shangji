from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import db_session
from app.schemas.collector import CollectorRunRequest, CollectorRunResponse
from app.services.collector_service import CollectorService

router = APIRouter()


@router.post("/run", response_model=CollectorRunResponse)
async def run_collector(
    payload: CollectorRunRequest,
    db: AsyncSession = Depends(db_session),
) -> CollectorRunResponse:
    return await CollectorService(db).run(payload)
