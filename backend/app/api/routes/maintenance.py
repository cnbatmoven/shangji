from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import db_session
from app.schemas.data_quality_review import (
    DataQualityReviewList,
    DataQualityReviewRead,
    DataQualityReviewResolveRequest,
    DataQualityReviewRunRead,
    DataQualityReviewRunRequest,
)
from app.schemas.retention import RetentionPolicyRead, RetentionRunRead, RetentionRunRequest
from app.schemas.source_url_review import (
    SourceUrlReviewCandidateRunRead,
    SourceUrlReviewCandidateRunRequest,
    SourceUrlReviewList,
    SourceUrlReviewRead,
    SourceUrlReviewResolveRequest,
    SourceUrlReviewRunRead,
    SourceUrlReviewRunRequest,
)
from app.services.retention_service import RetentionPolicy, RetentionService
from app.services.data_quality_review_service import DataQualityReviewService
from app.services.source_url_review_service import SourceUrlReviewService

router = APIRouter()


@router.get("/retention/policy", response_model=RetentionPolicyRead)
async def get_retention_policy() -> RetentionPolicyRead:
    return RetentionPolicyRead()


@router.post("/retention/run", response_model=RetentionRunRead)
async def run_retention(
    payload: Optional[RetentionRunRequest] = None,
    db: AsyncSession = Depends(db_session),
) -> RetentionRunRead:
    request = payload or RetentionRunRequest()
    return await RetentionService(db).run(RetentionPolicy(**request.model_dump()))


@router.get("/data-quality-reviews", response_model=DataQualityReviewList)
async def list_data_quality_reviews(
    status: str = "",
    review_status: str = "",
    limit: int = 100,
    db: AsyncSession = Depends(db_session),
) -> DataQualityReviewList:
    return await DataQualityReviewService(db).list_reviews(
        status=status or None,
        review_status=review_status or None,
        limit=max(1, min(limit, 500)),
    )


@router.post("/data-quality-reviews/run", response_model=DataQualityReviewRunRead)
async def run_data_quality_reviews(
    payload: DataQualityReviewRunRequest,
    db: AsyncSession = Depends(db_session),
) -> DataQualityReviewRunRead:
    return await DataQualityReviewService(db).run(payload)


@router.post("/data-quality-reviews/{review_id}/recheck", response_model=DataQualityReviewRead)
async def recheck_data_quality_review(
    review_id: str,
    db: AsyncSession = Depends(db_session),
) -> DataQualityReviewRead:
    try:
        return await DataQualityReviewService(db).recheck_review(review_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/data-quality-reviews/{review_id}/resolve", response_model=DataQualityReviewRead)
async def resolve_data_quality_review(
    review_id: str,
    payload: DataQualityReviewResolveRequest,
    db: AsyncSession = Depends(db_session),
) -> DataQualityReviewRead:
    try:
        return await DataQualityReviewService(db).resolve(review_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/source-url-reviews", response_model=SourceUrlReviewList)
async def list_source_url_reviews(
    status: str = "",
    review_status: str = "",
    page: int = 1,
    page_size: Optional[int] = None,
    limit: Optional[int] = None,
    db: AsyncSession = Depends(db_session),
) -> SourceUrlReviewList:
    resolved_page_size = page_size if page_size is not None else (limit if limit is not None else 20)
    return await SourceUrlReviewService(db).list_reviews(
        status=status or None,
        review_status=review_status or None,
        page=max(1, page),
        page_size=max(1, min(resolved_page_size, 100)),
    )


@router.post("/source-url-reviews/run", response_model=SourceUrlReviewRunRead)
async def run_source_url_reviews(
    payload: SourceUrlReviewRunRequest,
    db: AsyncSession = Depends(db_session),
) -> SourceUrlReviewRunRead:
    return await SourceUrlReviewService(db).run(payload)


@router.post("/source-url-reviews/discover-candidates", response_model=SourceUrlReviewCandidateRunRead)
async def discover_source_url_review_candidates(
    payload: SourceUrlReviewCandidateRunRequest,
    db: AsyncSession = Depends(db_session),
) -> SourceUrlReviewCandidateRunRead:
    return await SourceUrlReviewService(db).discover_candidates(payload)


@router.post("/source-url-reviews/{review_id}/discover-candidates", response_model=SourceUrlReviewRead)
async def discover_source_url_review_candidate(
    review_id: str,
    db: AsyncSession = Depends(db_session),
) -> SourceUrlReviewRead:
    try:
        return await SourceUrlReviewService(db).discover_candidates_for_review_id(review_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/source-url-reviews/{review_id}/recheck", response_model=SourceUrlReviewRead)
async def recheck_source_url_review(
    review_id: str,
    render_js: bool = True,
    db: AsyncSession = Depends(db_session),
) -> SourceUrlReviewRead:
    try:
        return await SourceUrlReviewService(db).recheck_review(review_id, render_js=render_js)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/source-url-reviews/{review_id}/resolve", response_model=SourceUrlReviewRead)
async def resolve_source_url_review(
    review_id: str,
    payload: SourceUrlReviewResolveRequest,
    db: AsyncSession = Depends(db_session),
) -> SourceUrlReviewRead:
    try:
        return await SourceUrlReviewService(db).resolve(review_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
