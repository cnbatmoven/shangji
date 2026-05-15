from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, status

from app.schemas.job import JobCreate, JobList, JobRead
from app.services.job_runner import run_job
from app.services.job_service import JobService

router = APIRouter()


@router.post("", response_model=JobRead, status_code=status.HTTP_202_ACCEPTED)
async def create_job(payload: JobCreate, background_tasks: BackgroundTasks) -> JobRead:
    try:
        job = await JobService().create(payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    background_tasks.add_task(run_job, job.id)
    return job


@router.get("", response_model=JobList)
async def list_jobs(limit: int = Query(default=20, ge=1, le=100)) -> JobList:
    return JobList(items=await JobService().list_recent(limit=limit))


@router.get("/{job_id}", response_model=JobRead)
async def get_job(job_id: str) -> JobRead:
    job = await JobService().get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.post("/{job_id}/retry", response_model=JobRead, status_code=status.HTTP_202_ACCEPTED)
async def retry_job(job_id: str, background_tasks: BackgroundTasks) -> JobRead:
    try:
        job = await JobService().retry(job_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Job not found") from exc
    background_tasks.add_task(run_job, job.id)
    return job
