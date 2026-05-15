from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import db_session
from app.repositories.subscription_repository import SubscriptionRepository
from app.schemas.common import Page
from app.schemas.subscription import (
    SubscriptionCreate,
    SubscriptionMatchRead,
    SubscriptionMatchRunRead,
    SubscriptionRead,
    SubscriptionUpdate,
    SubscriptionWithMatches,
)
from app.schemas.tender import TenderRead
from app.services.subscription_match_service import SubscriptionMatchRunResult, SubscriptionMatchService

router = APIRouter()


@router.get("", response_model=List[SubscriptionWithMatches])
async def list_subscriptions(
    status_filter: Optional[str] = None,
    db: AsyncSession = Depends(db_session),
) -> List[SubscriptionWithMatches]:
    subscriptions = await SubscriptionRepository(db).list(status=status_filter)
    match_summary = await SubscriptionMatchService(db).match_summary_by_subscription()
    response: List[SubscriptionWithMatches] = []
    for item in subscriptions:
        payload = SubscriptionWithMatches.model_validate(item)
        summary = match_summary.get(item.id, {})
        payload.matched_count = int(summary.get("count", 0))
        payload.last_matched_at = summary.get("last_matched_at")
        response.append(payload)
    return response


@router.post("", response_model=SubscriptionRead, status_code=status.HTTP_201_CREATED)
async def create_subscription(
    payload: SubscriptionCreate,
    db: AsyncSession = Depends(db_session),
) -> SubscriptionRead:
    return await SubscriptionRepository(db).create(payload)


@router.get("/{subscription_id}", response_model=SubscriptionRead)
async def get_subscription(subscription_id: str, db: AsyncSession = Depends(db_session)) -> SubscriptionRead:
    subscription = await SubscriptionRepository(db).get(subscription_id)
    if subscription is None:
        raise HTTPException(status_code=404, detail="Subscription not found")
    return subscription


@router.patch("/{subscription_id}", response_model=SubscriptionRead)
async def update_subscription(
    subscription_id: str,
    payload: SubscriptionUpdate,
    db: AsyncSession = Depends(db_session),
) -> SubscriptionRead:
    repository = SubscriptionRepository(db)
    subscription = await repository.get(subscription_id)
    if subscription is None:
        raise HTTPException(status_code=404, detail="Subscription not found")
    return await repository.update(subscription, payload)


@router.delete("/{subscription_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_subscription(subscription_id: str, db: AsyncSession = Depends(db_session)) -> None:
    repository = SubscriptionRepository(db)
    subscription = await repository.get(subscription_id)
    if subscription is None:
        raise HTTPException(status_code=404, detail="Subscription not found")
    await repository.delete(subscription)


@router.post("/matches/rebuild", response_model=SubscriptionMatchRunRead)
async def rebuild_subscription_matches(
    limit: int = Query(default=1000, ge=1, le=10000),
    notify: bool = Query(default=False),
    db: AsyncSession = Depends(db_session),
) -> SubscriptionMatchRunRead:
    result = await SubscriptionMatchService(db).backfill_recent(limit=limit, notify=notify)
    return _match_run_response(result)


@router.get("/{subscription_id}/matches", response_model=Page[TenderRead])
async def get_subscription_matches(
    subscription_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(db_session),
) -> Page[TenderRead]:
    subscription = await SubscriptionRepository(db).get(subscription_id)
    if subscription is None:
        raise HTTPException(status_code=404, detail="Subscription not found")
    items, total = await SubscriptionMatchService(db).list_subscription_tenders(subscription_id, page=page, page_size=page_size)
    return Page(items=items, total=total, page=page, page_size=page_size)


def _match_run_response(result: SubscriptionMatchRunResult) -> SubscriptionMatchRunRead:
    return SubscriptionMatchRunRead(
        scanned=result.scanned,
        created=result.created,
        existing=result.existing,
        notified=result.notified,
        failed=result.failed,
        skipped=result.skipped,
        items=[SubscriptionMatchRead.model_validate(item) for item in result.items],
    )
