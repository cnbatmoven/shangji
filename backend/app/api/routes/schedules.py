from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import db_session
from app.schemas.job import JobRead
from app.schemas.schedule import (
    DefaultScheduleResponse,
    ScheduleSummary,
    ScheduledTaskCreate,
    ScheduledTaskList,
    ScheduledTaskRead,
    ScheduledTaskRunLogList,
    ScheduledTaskUpdate,
    SchedulerWorkerStatus,
    SchedulerTickResponse,
)
from app.services.job_runner import run_job
from app.services.scheduler_runtime import get_scheduler_worker_status
from app.services.schedule_service import ScheduleService

router = APIRouter()


@router.get("", response_model=ScheduledTaskList)
async def list_scheduled_tasks(db: AsyncSession = Depends(db_session)) -> ScheduledTaskList:
    return ScheduledTaskList(items=await ScheduleService(db).list())


@router.post("", response_model=ScheduledTaskRead, status_code=status.HTTP_201_CREATED)
async def create_scheduled_task(
    payload: ScheduledTaskCreate,
    db: AsyncSession = Depends(db_session),
) -> ScheduledTaskRead:
    try:
        return await ScheduleService(db).create(payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/defaults", response_model=DefaultScheduleResponse, status_code=status.HTTP_201_CREATED)
async def create_default_scheduled_tasks(db: AsyncSession = Depends(db_session)) -> DefaultScheduleResponse:
    return await ScheduleService(db).create_defaults()


@router.post("/tick", response_model=SchedulerTickResponse)
async def run_scheduler_tick(
    due_limit: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(db_session),
) -> SchedulerTickResponse:
    return await ScheduleService(db).tick(due_limit=due_limit)


@router.get("/worker-status", response_model=SchedulerWorkerStatus)
async def get_scheduler_worker_runtime_status() -> SchedulerWorkerStatus:
    return await get_scheduler_worker_status()


@router.get("/summary", response_model=ScheduleSummary)
async def get_schedule_summary(db: AsyncSession = Depends(db_session)) -> ScheduleSummary:
    return await ScheduleService(db).summary()


@router.get("/{task_id}/logs", response_model=ScheduledTaskRunLogList)
async def list_scheduled_task_logs(
    task_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(db_session),
) -> ScheduledTaskRunLogList:
    service = ScheduleService(db)
    task = await service.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Scheduled task not found")
    return ScheduledTaskRunLogList(items=await service.list_run_logs(task_id, limit=limit))


@router.get("/{task_id}", response_model=ScheduledTaskRead)
async def get_scheduled_task(task_id: str, db: AsyncSession = Depends(db_session)) -> ScheduledTaskRead:
    task = await ScheduleService(db).get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Scheduled task not found")
    return task


@router.patch("/{task_id}", response_model=ScheduledTaskRead)
async def update_scheduled_task(
    task_id: str,
    payload: ScheduledTaskUpdate,
    db: AsyncSession = Depends(db_session),
) -> ScheduledTaskRead:
    service = ScheduleService(db)
    task = await service.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Scheduled task not found")
    try:
        return await service.update(task, payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_scheduled_task(task_id: str, db: AsyncSession = Depends(db_session)) -> None:
    task = await ScheduleService(db).get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Scheduled task not found")
    await ScheduleService(db).delete(task_id)


@router.post("/{task_id}/run-now", response_model=JobRead, status_code=status.HTTP_202_ACCEPTED)
async def run_scheduled_task_now(
    task_id: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(db_session),
) -> JobRead:
    service = ScheduleService(db)
    task = await service.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Scheduled task not found")
    job = await service.trigger_now(task)
    background_tasks.add_task(run_job, job.id)
    return job
