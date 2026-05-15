from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.attachment import TenderAttachment
from app.models.event import TenderEvent
from app.models.tender import Tender
from app.repositories.tender_repository import TenderRepository
from app.schemas.tender import TenderCreate
from app.services.business_category import classify_tender_business_category
from app.services.dedup import content_hash, normalize_text, project_key
from app.services.search import index_tender
from app.services.subscription_match_service import SubscriptionMatchService


@dataclass(frozen=True)
class TenderIngestResult:
    tender: Tender
    created: bool


class TenderService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repository = TenderRepository(db)

    async def ingest(self, payload: TenderCreate) -> Tender:
        result = await self.ingest_with_status(payload)
        return result.tender

    async def ingest_with_status(self, payload: TenderCreate) -> TenderIngestResult:
        raw_content = normalize_text(payload.raw_content or payload.normalized_text or payload.title)
        normalized = normalize_text(payload.normalized_text or raw_content)
        classification = await classify_tender_business_category(payload, normalized_text=normalized)
        tender = Tender(
            **payload.model_dump(
                exclude={
                    "source_url",
                    "raw_content",
                    "normalized_text",
                    "attachments",
                    "events",
                    "business_category",
                    "category_confidence",
                    "category_reason",
                    "category_source",
                    "category_model",
                    "category_classified_at",
                }
            ),
            source_url=str(payload.source_url),
            business_category=classification.category,
            category_confidence=classification.confidence,
            category_reason=classification.reason,
            category_source=classification.source,
            category_model=classification.model,
            category_classified_at=classification.classified_at,
            raw_content=raw_content,
            normalized_text=normalized,
            content_hash=content_hash(raw_content),
            project_key=project_key(payload.title, payload.buyer_name, payload.publish_time),
        )
        tender.attachments = [
            TenderAttachment(**item.model_dump(exclude={"source_url"}), source_url=str(item.source_url))
            for item in payload.attachments
        ]
        events = payload.events or [
            {
                "event_type": "发布",
                "event_title": payload.title,
                "event_time": payload.publish_time,
                "source_url": payload.source_url,
                "content_hash": None,
            }
        ]
        tender.events = [
            TenderEvent(
                **{
                    **(
                        item.model_dump(exclude={"source_url"})
                        if hasattr(item, "model_dump")
                        else {key: value for key, value in item.items() if key != "source_url"}
                    ),
                    "source_url": str(item.source_url if hasattr(item, "source_url") else item["source_url"]),
                    "project_key": tender.project_key,
                    "content_hash": (
                        item.content_hash
                        if hasattr(item, "content_hash") and item.content_hash
                        else content_hash(
                            f"{item.event_title if hasattr(item, 'event_title') else item['event_title']} "
                            f"{item.source_url if hasattr(item, 'source_url') else item['source_url']}"
                        )
                    ),
                }
            )
            for item in events
        ]
        saved, created = await self.repository.upsert_by_source_url_with_status(tender)
        await index_tender(saved)
        await SubscriptionMatchService(self.db).match_tender(saved, notify=True)
        return TenderIngestResult(tender=saved, created=created)
