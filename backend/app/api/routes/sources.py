from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import db_session
from app.models.source_run_log import SourceRunLog
from app.schemas.collector import CollectorRunResponse
from app.repositories.source_repository import TenderSourceRepository
from app.schemas.source import (
    SourceAuthorizationCompleteRequest,
    SourceAuthorizationRead,
    SourceAuthorizationRevokeRequest,
    SourceAuthorizationStartRequest,
    SourceRunLogRead,
    TenderSourceCreate,
    TenderSourceRead,
    TenderSourceUpdate,
)
from app.services.collector_service import CollectorService
from app.services.source_authorization_service import SourceAuthorizationService
from app.services.source_url_validator import SourceUrlValidationError, validate_source_url

router = APIRouter()


@router.get("", response_model=List[TenderSourceRead])
async def list_sources(
    status_filter: Optional[str] = None,
    db: AsyncSession = Depends(db_session),
) -> List[TenderSourceRead]:
    sources = await TenderSourceRepository(db).list(status=status_filter)
    await _attach_latest_run_logs(db, sources)
    return sources


@router.post("", response_model=TenderSourceRead, status_code=status.HTTP_201_CREATED)
async def create_source(
    payload: TenderSourceCreate,
    db: AsyncSession = Depends(db_session),
) -> TenderSourceRead:
    payload = await _validate_source_url_payload(payload)
    return await TenderSourceRepository(db).create(payload)


@router.get("/{source_id}/logs", response_model=List[SourceRunLogRead])
async def list_source_logs(
    source_id: str,
    limit: int = Query(default=30, ge=1, le=200),
    db: AsyncSession = Depends(db_session),
) -> List[SourceRunLogRead]:
    result = await db.execute(
        select(SourceRunLog)
        .where(SourceRunLog.source_id == source_id)
        .order_by(SourceRunLog.created_at.desc())
        .limit(limit)
    )
    return list(result.scalars().all())


@router.post("/{source_id}/run", response_model=CollectorRunResponse)
async def run_source_now(
    source_id: str,
    limit: int = Query(default=20, ge=1, le=100),
    pages: int = Query(default=1, ge=1, le=5),
    db: AsyncSession = Depends(db_session),
) -> CollectorRunResponse:
    try:
        return await CollectorService(db).run_source(source_id, limit=limit, pages=pages)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/{source_id}/authorization", response_model=SourceAuthorizationRead)
async def get_source_authorization(
    source_id: str,
    db: AsyncSession = Depends(db_session),
) -> SourceAuthorizationRead:
    service = SourceAuthorizationService(db)
    source = await service.get_source(source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="Source not found")
    return await service.read(source)


@router.post("/{source_id}/authorization/start", response_model=SourceAuthorizationRead)
async def start_source_authorization(
    source_id: str,
    payload: SourceAuthorizationStartRequest,
    db: AsyncSession = Depends(db_session),
) -> SourceAuthorizationRead:
    service = SourceAuthorizationService(db)
    source = await service.get_source(source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="Source not found")
    try:
        return await service.start(source, payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/{source_id}/authorization/complete", response_model=SourceAuthorizationRead)
async def complete_source_authorization(
    source_id: str,
    payload: SourceAuthorizationCompleteRequest,
    db: AsyncSession = Depends(db_session),
) -> SourceAuthorizationRead:
    service = SourceAuthorizationService(db)
    source = await service.get_source(source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="Source not found")
    try:
        return await service.complete(source, payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/{source_id}/authorization/revoke", response_model=SourceAuthorizationRead)
async def revoke_source_authorization(
    source_id: str,
    payload: SourceAuthorizationRevokeRequest,
    db: AsyncSession = Depends(db_session),
) -> SourceAuthorizationRead:
    service = SourceAuthorizationService(db)
    source = await service.get_source(source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="Source not found")
    return await service.revoke(source, payload)


@router.get("/{source_id}", response_model=TenderSourceRead)
async def get_source(source_id: str, db: AsyncSession = Depends(db_session)) -> TenderSourceRead:
    source = await TenderSourceRepository(db).get(source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="Source not found")
    await _attach_latest_run_logs(db, [source])
    return source


@router.patch("/{source_id}", response_model=TenderSourceRead)
async def update_source(
    source_id: str,
    payload: TenderSourceUpdate,
    db: AsyncSession = Depends(db_session),
) -> TenderSourceRead:
    repository = TenderSourceRepository(db)
    source = await repository.get(source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="Source not found")
    payload = await _validate_source_url_payload(payload)
    return await repository.update(source, payload)


async def _attach_latest_run_logs(db: AsyncSession, sources: list) -> None:
    source_ids = [source.id for source in sources]
    if not source_ids:
        return
    result = await db.execute(
        select(SourceRunLog)
        .where(SourceRunLog.source_id.in_(source_ids))
        .order_by(SourceRunLog.created_at.desc())
        .limit(max(200, len(source_ids) * 5))
    )
    latest_by_source = {}
    for log in result.scalars().all():
        if log.source_id not in latest_by_source:
            latest_by_source[log.source_id] = log
    for source in sources:
        latest = latest_by_source.get(source.id)
        if latest:
            source.last_run_status = latest.status
            source.last_run_error = latest.error_message
            source.last_run_at = latest.created_at


async def _validate_source_url_payload(payload):
    base_url = getattr(payload, "base_url", None)
    if base_url is None:
        return payload
    try:
        validation = await validate_source_url(str(base_url))
    except SourceUrlValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return payload.model_copy(update={"base_url": validation.final_url})
