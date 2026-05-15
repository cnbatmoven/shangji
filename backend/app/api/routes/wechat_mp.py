from typing import Optional

from fastapi import APIRouter, Body, Depends, File, HTTPException, UploadFile
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import db_session
from app.core.config import get_settings
from app.schemas.wechat_mp import (
    DiscoveredSourceCandidateList,
    DiscoveredSourceCandidateRead,
    WechatMpArticleLinkList,
    WechatMpConfig,
    WechatMpConfigRead,
    WechatMpOriginalNoticeAcceptRequest,
    WechatMpPublicSourceCreate,
    WechatMpPublicSourceRead,
    WechatMpPublicSourceSyncRequest,
    WechatMpPublicImportRequest,
    WechatMpPublicImportResponse,
    WechatMpValidationResponse,
    WechatMpSyncResponse,
)
from app.services.source_discovery_service import SourceDiscoveryService
from app.services.source_url_validator import SourceUrlValidationError
from app.services.wechat_mp_service import WechatMpService
from app.services.wechat_mp_public_import import WechatMpPublicImportService

router = APIRouter()


@router.get("/config", response_model=WechatMpConfigRead)
async def get_wechat_mp_config() -> WechatMpConfigRead:
    try:
        return WechatMpService().read_config()
    except (ValueError, ValidationError) as exc:
        raise HTTPException(status_code=422, detail=f"Invalid WeChat MP config: {exc}") from exc


@router.put("/config", response_model=WechatMpConfigRead)
async def save_wechat_mp_config(payload: WechatMpConfig) -> WechatMpConfigRead:
    try:
        return WechatMpService().save_config(payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/sync", response_model=WechatMpSyncResponse)
async def sync_wechat_mp(api_base_url: str = "") -> WechatMpSyncResponse:
    try:
        return await WechatMpService().run_sync(api_base_url=api_base_url)
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/validate", response_model=WechatMpValidationResponse)
async def validate_wechat_mp_config() -> WechatMpValidationResponse:
    try:
        return WechatMpService().validate_config_details()
    except (ValueError, ValidationError) as exc:
        raise HTTPException(status_code=422, detail=f"Invalid WeChat MP config: {exc}") from exc


@router.post("/upload-csv")
async def upload_wechat_mp_csv(file: UploadFile = File(...)) -> dict[str, str]:
    if not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=422, detail="Only CSV files are supported")
    max_bytes = get_settings().wechat_mp_upload_max_bytes
    content = await file.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise HTTPException(status_code=413, detail=f"CSV file exceeds {max_bytes} bytes")
    try:
        path = WechatMpService().save_uploaded_csv(file.filename, content)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"path": path}


@router.post("/import-public-links", response_model=WechatMpPublicImportResponse)
async def import_public_wechat_links(
    payload: WechatMpPublicImportRequest,
    db: AsyncSession = Depends(db_session),
) -> WechatMpPublicImportResponse:
    try:
        return await WechatMpPublicImportService().import_links(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/public-sources", response_model=WechatMpPublicSourceRead)
async def create_public_wechat_source(
    payload: WechatMpPublicSourceCreate,
    db: AsyncSession = Depends(db_session),
) -> WechatMpPublicSourceRead:
    return await WechatMpPublicImportService().create_source(db, payload)


@router.post("/public-sources/{source_id}/sync", response_model=WechatMpPublicImportResponse)
async def sync_public_wechat_source(
    source_id: str,
    payload: WechatMpPublicSourceSyncRequest = Body(default_factory=WechatMpPublicSourceSyncRequest),
    db: AsyncSession = Depends(db_session),
) -> WechatMpPublicImportResponse:
    try:
        return await WechatMpPublicImportService().sync_source(db, source_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/public-links", response_model=WechatMpArticleLinkList)
async def list_public_wechat_links(
    source_id: str = "",
    status: str = "",
    page: int = 1,
    page_size: Optional[int] = None,
    limit: Optional[int] = None,
    db: AsyncSession = Depends(db_session),
) -> WechatMpArticleLinkList:
    resolved_page_size = page_size if page_size is not None else (limit if limit is not None else 20)
    return await WechatMpPublicImportService().list_links(
        db,
        source_id=source_id or None,
        status=status or None,
        page=max(1, page),
        page_size=max(1, min(resolved_page_size, 100)),
    )


@router.post("/public-links/{link_id}/retry", response_model=WechatMpPublicImportResponse)
async def retry_public_wechat_link(
    link_id: str,
    db: AsyncSession = Depends(db_session),
) -> WechatMpPublicImportResponse:
    try:
        return await WechatMpPublicImportService().retry_link(db, link_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post(
    "/public-links/{link_id}/original-candidates/{candidate_id}/accept",
    response_model=WechatMpPublicImportResponse,
)
async def accept_public_wechat_original_notice_candidate(
    link_id: str,
    candidate_id: str,
    payload: WechatMpOriginalNoticeAcceptRequest = Body(default_factory=WechatMpOriginalNoticeAcceptRequest),
    db: AsyncSession = Depends(db_session),
) -> WechatMpPublicImportResponse:
    try:
        return await WechatMpPublicImportService().accept_original_notice_candidate(db, link_id, candidate_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/discovered-sources", response_model=DiscoveredSourceCandidateList)
async def list_discovered_sources(
    status: str = "pending_review",
    page: int = 1,
    page_size: Optional[int] = None,
    limit: Optional[int] = None,
    db: AsyncSession = Depends(db_session),
) -> DiscoveredSourceCandidateList:
    resolved_page_size = page_size if page_size is not None else (limit if limit is not None else 20)
    return await SourceDiscoveryService().list_candidates(
        db,
        status=status or None,
        page=max(1, page),
        page_size=max(1, min(resolved_page_size, 100)),
    )


@router.post("/discovered-sources/{candidate_id}/connect", response_model=DiscoveredSourceCandidateRead)
async def connect_discovered_source(
    candidate_id: str,
    db: AsyncSession = Depends(db_session),
) -> DiscoveredSourceCandidateRead:
    try:
        return await SourceDiscoveryService().connect_candidate(db, candidate_id)
    except SourceUrlValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/discovered-sources/{candidate_id}/ignore", response_model=DiscoveredSourceCandidateRead)
async def ignore_discovered_source(
    candidate_id: str,
    db: AsyncSession = Depends(db_session),
) -> DiscoveredSourceCandidateRead:
    try:
        return await SourceDiscoveryService().ignore_candidate(db, candidate_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
