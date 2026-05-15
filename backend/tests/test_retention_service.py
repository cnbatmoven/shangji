from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

from app.services.retention_service import RetentionService


def namespace(**kwargs):
    return SimpleNamespace(**kwargs)


def test_archive_payload_preserves_review_subscription_and_opportunity_audit_trail() -> None:
    now = datetime(2026, 5, 14, tzinfo=timezone.utc)
    tender = namespace(
        raw_content="raw",
        normalized_text="normalized",
        attachments=[],
        events=[],
        source_url_reviews=[
            namespace(
                status="valid",
                review_status="resolved",
                final_url="https://source.example.com/detail/1",
                page_title="Notice detail",
                reason="matched",
                evidence={"verify_tls": True, "project_number_match": True},
                checked_count=2,
                checked_at=now,
                resolved_by="system",
                resolved_at=now,
                resolution_note="auto",
                created_at=now,
                updated_at=now,
            )
        ],
        data_quality_reviews=[
            namespace(
                status="needs_review",
                review_status="pending",
                issue_count=1,
                issues=[{"field": "buyer_name", "type": "missing"}],
                evidence={"raw": "fixture"},
                checked_count=1,
                checked_at=now,
                resolved_by=None,
                resolved_at=None,
                resolution_note=None,
                created_at=now,
                updated_at=now,
            )
        ],
        subscription_matches=[
            namespace(
                subscription_id="sub-1",
                subscription_name="Marketing",
                matched_channels=["email"],
                notification_status="sent",
                notification_results=[{"channel": "email", "recipient": "a***@example.com"}],
                last_error=None,
                matched_at=now,
                notified_at=now,
                created_at=now,
                updated_at=now,
            )
        ],
        opportunities=[
            namespace(
                id="opp-1",
                status="tracking",
                owner_department="Sales",
                owner_user="owner@example.com",
                collaborators=["bd@example.com"],
                note="Follow this tender",
                abandon_reason=None,
                is_favorite=True,
                is_ignored=False,
                suppress_reminder=False,
                reminder_at=now,
                reminder_sent_at=None,
                reminder_channels=["email"],
                created_by="owner@example.com",
                updated_by="owner@example.com",
                created_at=now,
                updated_at=now,
                follow_ups=[
                    namespace(
                        action_type="note",
                        content="called buyer",
                        status_from="new",
                        status_to="tracking",
                        created_by="owner@example.com",
                        created_at=now,
                    )
                ],
                notification_logs=[
                    namespace(
                        channel="email",
                        recipient="o***@example.com",
                        status="sent",
                        subject="notice",
                        error_message=None,
                        sent_at=now,
                        created_at=now,
                    )
                ],
            )
        ],
        budget_amount=Decimal("10"),
    )

    payload = RetentionService(None)._archive_payload(tender)

    assert payload["source_url_reviews"][0]["evidence"]["verify_tls"] is True
    assert payload["data_quality_reviews"][0]["issues"][0]["field"] == "buyer_name"
    assert payload["subscription_matches"][0]["notification_status"] == "sent"
    assert payload["opportunities"][0]["follow_ups"][0]["content"] == "called buyer"
    assert payload["opportunities"][0]["notification_logs"][0]["recipient"] == "o***@example.com"
