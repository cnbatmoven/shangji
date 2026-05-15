from typing import Any, Dict

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import db_session
from app.services.attachment_archive_service import AttachmentArchiveService

router = APIRouter()


@router.post("/archive", response_model=Dict[str, Any])
async def archive_attachments(
    limit: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(db_session),
) -> Dict[str, Any]:
    return await AttachmentArchiveService(db).archive_pending(limit=limit)
