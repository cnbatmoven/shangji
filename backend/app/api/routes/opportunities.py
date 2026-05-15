from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import db_session
from app.schemas.opportunity import (
    OpportunityCreate,
    OpportunityDiscoverRequest,
    OpportunityDiscoverResponse,
    OpportunityFollowUpCreate,
    OpportunityFollowUpRead,
    OpportunityFromTenderCreate,
    OpportunityNotificationSettingsRead,
    OpportunityNotifyRequest,
    OpportunityNotifyResponse,
    OpportunityPage,
    OpportunityRead,
    OpportunityReminderRunResponse,
    OpportunityUpdate,
)
from app.services.opportunity_service import OpportunityService

router = APIRouter()


@router.get("", response_model=OpportunityPage)
async def list_opportunities(
    q: str = Query(default=None),
    status_filter: str = Query(default=None, alias="status"),
    owner_department: str = Query(default=None),
    owner_user: str = Query(default=None),
    favorite_only: bool = Query(default=False),
    include_ignored: bool = Query(default=False),
    reminder_due: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    db: AsyncSession = Depends(db_session),
) -> OpportunityPage:
    items, total = await OpportunityService(db).list(
        q=q,
        status=status_filter,
        owner_department=owner_department,
        owner_user=owner_user,
        favorite_only=favorite_only,
        include_ignored=include_ignored,
        reminder_due=reminder_due,
        page=page,
        page_size=page_size,
    )
    return OpportunityPage(items=items, total=total, page=page, page_size=page_size)


@router.post("", response_model=OpportunityRead, status_code=status.HTTP_201_CREATED)
async def create_opportunity(payload: OpportunityCreate, db: AsyncSession = Depends(db_session)) -> OpportunityRead:
    try:
        return await OpportunityService(db).create(payload)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Tender not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/from-tender/{tender_id}", response_model=OpportunityRead, status_code=status.HTTP_201_CREATED)
async def create_opportunity_from_tender(
    tender_id: str,
    payload: OpportunityFromTenderCreate,
    db: AsyncSession = Depends(db_session),
) -> OpportunityRead:
    try:
        return await OpportunityService(db).upsert_from_tender(tender_id, payload)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Tender not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/discover", response_model=OpportunityDiscoverResponse)
async def discover_opportunities(
    payload: OpportunityDiscoverRequest,
    db: AsyncSession = Depends(db_session),
) -> OpportunityDiscoverResponse:
    return await OpportunityService(db).discover(payload)


@router.get("/notification-settings", response_model=OpportunityNotificationSettingsRead)
async def get_notification_settings(db: AsyncSession = Depends(db_session)) -> OpportunityNotificationSettingsRead:
    return OpportunityService(db).notification_settings()


@router.post("/deadline-reminders/run", response_model=OpportunityReminderRunResponse)
async def run_deadline_reminders(
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(db_session),
) -> OpportunityReminderRunResponse:
    return await OpportunityService(db).run_deadline_reminders(limit=limit)


@router.get("/{opportunity_id}", response_model=OpportunityRead)
async def get_opportunity(opportunity_id: str, db: AsyncSession = Depends(db_session)) -> OpportunityRead:
    opportunity = await OpportunityService(db).get(opportunity_id)
    if opportunity is None:
        raise HTTPException(status_code=404, detail="Opportunity not found")
    return opportunity


@router.patch("/{opportunity_id}", response_model=OpportunityRead)
async def update_opportunity(
    opportunity_id: str,
    payload: OpportunityUpdate,
    db: AsyncSession = Depends(db_session),
) -> OpportunityRead:
    service = OpportunityService(db)
    opportunity = await service.get(opportunity_id)
    if opportunity is None:
        raise HTTPException(status_code=404, detail="Opportunity not found")
    try:
        return await service.update(opportunity, payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/{opportunity_id}/follow-ups", response_model=OpportunityFollowUpRead, status_code=status.HTTP_201_CREATED)
async def add_follow_up(
    opportunity_id: str,
    payload: OpportunityFollowUpCreate,
    db: AsyncSession = Depends(db_session),
) -> OpportunityFollowUpRead:
    service = OpportunityService(db)
    opportunity = await service.get(opportunity_id)
    if opportunity is None:
        raise HTTPException(status_code=404, detail="Opportunity not found")
    return await service.add_follow_up(opportunity, payload)


@router.post("/{opportunity_id}/notify", response_model=OpportunityNotifyResponse)
async def notify_opportunity(
    opportunity_id: str,
    payload: OpportunityNotifyRequest,
    db: AsyncSession = Depends(db_session),
) -> OpportunityNotifyResponse:
    service = OpportunityService(db)
    opportunity = await service.get(opportunity_id)
    if opportunity is None:
        raise HTTPException(status_code=404, detail="Opportunity not found")
    return await service.notify(opportunity, payload)
