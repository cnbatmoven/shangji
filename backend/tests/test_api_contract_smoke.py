import json
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.api import deps
from app.api.routes import dashboard as dashboard_routes
from app.api.routes import health as health_routes
from app.api.routes import jobs as job_routes
from app.api.routes import maintenance as maintenance_routes
from app.api.routes import schedules as schedule_routes
from app.api.routes import search as search_routes
from app.api.routes import subscriptions as subscription_routes
from app.api.routes import wechat_mp as wechat_routes
from app.main import app
from app.schemas.dashboard import DashboardSummary
from app.schemas.data_quality_review import DataQualityReviewRunRead
from app.schemas.job import JobRead
from app.schemas.schedule import ScheduleSummary, SchedulerWorkerStatus
from app.schemas.source_url_review import (
    SourceUrlReviewCandidateRunRead,
    SourceUrlReviewList,
    SourceUrlReviewRead,
    SourceUrlReviewRunRead,
)
from app.schemas.wechat_mp import (
    DiscoveredSourceCandidateList,
    WechatMpArticleLinkList,
    WechatMpPublicImportResponse,
)


@pytest_asyncio.fixture
async def client():
    async def fake_db_session():
        yield object()

    app.dependency_overrides[deps.db_session] = fake_db_session
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as item:
        yield item
    app.dependency_overrides.clear()


def tender_payload(**overrides):
    now = datetime(2026, 5, 12, tzinfo=timezone.utc)
    payload = {
        "id": "tender-1",
        "source_id": "source-1",
        "source_name": "Fixture Source",
        "source_url": "https://example.test/notices/1",
        "title": "Display procurement notice",
        "announcement_type": "procurement_notice",
        "procurement_method": "open",
        "buyer_name": "Example Buyer",
        "agency_name": None,
        "region_code": None,
        "region_name": "Shanghai",
        "industry_tags": ["display"],
        "keywords": ["display"],
        "budget_amount": None,
        "currency": "CNY",
        "publish_time": now,
        "bid_deadline": now,
        "status": "open",
        "business_category": "marketing",
        "category_confidence": 0.9,
        "category_reason": "fixture",
        "category_source": "rules",
        "category_model": None,
        "category_classified_at": now,
        "raw_content": "raw",
        "normalized_text": "normalized",
        "is_favorite": False,
        "content_hash": "hash-1",
        "project_key": "project-1",
        "created_at": now,
        "updated_at": now,
    }
    payload.update(overrides)
    return payload


def source_review_read(**overrides):
    now = datetime(2026, 5, 12, tzinfo=timezone.utc)
    payload = {
        "id": "review-1",
        "tender_id": "tender-1",
        "source_id": "source-1",
        "source_name": "Fixture Source",
        "tender_title": "Display procurement notice",
        "source_url": "https://example.test/notices/list",
        "final_url": "https://example.test/notices/1",
        "page_title": "Display procurement notice",
        "status": "needs_review",
        "review_status": "pending",
        "reason": "candidate found",
        "evidence": {},
        "candidates": [
            {
                "url": "https://example.test/notices/1",
                "final_url": "https://example.test/notices/1",
                "label": "notice detail",
                "score": 96,
                "validation_status": "accepted",
                "evidence": {"project_number_match": True},
            }
        ],
        "checked_count": 1,
        "checked_at": now,
        "created_at": now,
        "updated_at": now,
    }
    payload.update(overrides)
    return SourceUrlReviewRead(**payload)


def subscription_payload(**overrides):
    now = datetime(2026, 5, 12, tzinfo=timezone.utc)
    payload = {
        "id": "sub-1",
        "name": "Display opportunities",
        "owner_department": "Sales",
        "owner_user": "sales@example.test",
        "match_mode": "any",
        "keywords": ["display"],
        "excluded_keywords": [],
        "regions": ["Shanghai"],
        "source_types": [],
        "announcement_types": [],
        "min_budget_amount": None,
        "channels": ["email"],
        "status": "active",
        "created_at": now,
        "updated_at": now,
    }
    payload.update(overrides)
    return payload


@pytest.mark.asyncio
async def test_health_contract(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_wechat_config_contract_accepts_existing_200_limit(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    config_path = tmp_path / "wechat-mp-sources.json"
    config_path.write_text(
        json.dumps(
            {
                "api_base_url": "http://127.0.0.1:8020/api/v1",
                "default_since_days": 2,
                "accounts": [
                    {
                        "name": "fixture account",
                        "sync_mode": "wechat_freepublish_api",
                        "app_id_env": "WECHAT_MP_APP_ID",
                        "app_secret_env": "WECHAT_MP_APP_SECRET",
                        "limit": 200,
                        "since_days": 0,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("WECHAT_MP_CONFIG_FILE", str(config_path))

    response = await client.get("/api/v1/wechat-mp/config")
    body = response.json()

    assert response.status_code == 200
    assert body["config_exists"] is True
    assert body["accounts"][0]["limit"] == 200


@pytest.mark.asyncio
async def test_wechat_config_contract_reports_invalid_config_as_422(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    config_path = tmp_path / "wechat-mp-sources.json"
    config_path.write_text(
        json.dumps(
            {
                "accounts": [
                    {
                        "name": "fixture account",
                        "sync_mode": "wechat_freepublish_api",
                        "app_id_env": "WECHAT_MP_APP_ID",
                        "app_secret_env": "WECHAT_MP_APP_SECRET",
                        "limit": 1001,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("WECHAT_MP_CONFIG_FILE", str(config_path))

    response = await client.get("/api/v1/wechat-mp/config")
    body = response.json()

    assert response.status_code == 422
    assert "Invalid WeChat MP config" in body["detail"]


@pytest.mark.asyncio
async def test_version_contract_exposes_runtime_urls(client: AsyncClient) -> None:
    response = await client.get("/api/v1/version")
    body = response.json()

    assert response.status_code == 200
    assert body["status"] == "ok"
    assert body["version"]
    assert body["api_base_url"].endswith("/api/v1")
    assert body["public_frontend_url"]
    assert "source_render_browser_enabled" in body


@pytest.mark.asyncio
async def test_renderer_health_contract_reports_runtime_status(client: AsyncClient, monkeypatch) -> None:
    monkeypatch.setattr(
        health_routes,
        "browser_renderer_health",
        lambda: {
            "status": "disabled",
            "enabled": False,
            "node_command": "node",
            "node_found": False,
            "script_exists": True,
            "max_concurrency": 2,
        },
    )

    response = await client.get("/api/v1/health/renderer")
    body = response.json()

    assert response.status_code == 200
    assert body["status"] == "disabled"
    assert body["enabled"] is False
    assert body["node_found"] is False


@pytest.mark.asyncio
async def test_search_health_contract_reports_index_status(client: AsyncClient, monkeypatch) -> None:
    monkeypatch.setattr(
        health_routes,
        "search_health",
        lambda: {"status": "degraded", "index": "tenders_v1", "exists": False, "reason": "index_missing"},
    )

    response = await client.get("/api/v1/health/search")
    body = response.json()

    assert response.status_code == 200
    assert body["status"] == "degraded"
    assert body["index"] == "tenders_v1"


@pytest.mark.asyncio
async def test_dashboard_summary_contract_exposes_workbench_risk_counts(client: AsyncClient, monkeypatch) -> None:
    now = datetime(2026, 5, 12, tzinfo=timezone.utc)

    class FakeDashboardService:
        def __init__(self, _db):
            pass

        async def summary(self):
            return DashboardSummary(
                today_new_tenders=12,
                active_opportunities=3,
                source_online_rate=80.0,
                abnormal_sources=2,
                degraded_jobs=1,
                recent_job_total=20,
                recent_job_failed=2,
                recent_job_success_rate=90.0,
                pending_source_url_reviews=4,
                source_url_needs_render=3,
                pending_data_quality_reviews=5,
                failed_wechat_links=6,
                failed_attachments=7,
                total_tenders=100,
                total_sources=10,
                active_subscriptions=2,
                source_type_distribution=[],
                industry_distribution=[],
                region_distribution=[],
                recent_tenders=[tender_payload(id="tender-recent", created_at=now, updated_at=now)],
            )

    monkeypatch.setattr(dashboard_routes, "DashboardService", FakeDashboardService)

    response = await client.get("/api/v1/dashboard/summary")
    body = response.json()

    assert response.status_code == 200
    assert body["today_new_tenders"] == 12
    assert body["degraded_jobs"] == 1
    assert body["recent_job_success_rate"] == 90.0
    assert body["recent_job_failed"] == 2
    assert body["pending_source_url_reviews"] == 4
    assert body["source_url_needs_render"] == 3
    assert body["pending_data_quality_reviews"] == 5
    assert body["failed_wechat_links"] == 6
    assert body["failed_attachments"] == 7


@pytest.mark.asyncio
async def test_list_subscriptions_contract_uses_persisted_match_summary(client: AsyncClient, monkeypatch) -> None:
    last_matched_at = datetime(2026, 5, 13, 9, 30, tzinfo=timezone.utc)
    captured = {}

    class FakeSubscriptionRepository:
        def __init__(self, _db):
            pass

        async def list(self, status=None):
            captured["status"] = status
            return [SimpleNamespace(**subscription_payload())]

    class FakeSubscriptionMatchService:
        def __init__(self, _db):
            pass

        async def match_summary_by_subscription(self):
            return {"sub-1": {"count": 7, "last_matched_at": last_matched_at}}

    monkeypatch.setattr(subscription_routes, "SubscriptionRepository", FakeSubscriptionRepository)
    monkeypatch.setattr(subscription_routes, "SubscriptionMatchService", FakeSubscriptionMatchService)

    response = await client.get("/api/v1/subscriptions", params={"status_filter": "active"})
    body = response.json()

    assert response.status_code == 200
    assert captured["status"] == "active"
    assert body[0]["id"] == "sub-1"
    assert body[0]["matched_count"] == 7
    assert body[0]["last_matched_at"].startswith("2026-05-13T09:30:00")


@pytest.mark.asyncio
async def test_subscription_matches_contract_returns_persisted_tender_page(client: AsyncClient, monkeypatch) -> None:
    captured = {}

    class FakeSubscriptionRepository:
        def __init__(self, _db):
            pass

        async def get(self, subscription_id):
            captured["subscription_id"] = subscription_id
            return SimpleNamespace(**subscription_payload(id=subscription_id))

    class FakeSubscriptionMatchService:
        def __init__(self, _db):
            pass

        async def list_subscription_tenders(self, subscription_id, page=1, page_size=20):
            captured["matches_args"] = (subscription_id, page, page_size)
            return [SimpleNamespace(**tender_payload(id="tender-match"))], 1

    monkeypatch.setattr(subscription_routes, "SubscriptionRepository", FakeSubscriptionRepository)
    monkeypatch.setattr(subscription_routes, "SubscriptionMatchService", FakeSubscriptionMatchService)

    response = await client.get("/api/v1/subscriptions/sub-1/matches", params={"page": 2, "page_size": 5})
    body = response.json()

    assert response.status_code == 200
    assert captured["subscription_id"] == "sub-1"
    assert captured["matches_args"] == ("sub-1", 2, 5)
    assert body["total"] == 1
    assert body["items"][0]["id"] == "tender-match"


@pytest.mark.asyncio
async def test_rebuild_subscription_matches_contract(client: AsyncClient, monkeypatch) -> None:
    captured = {}

    class FakeSubscriptionMatchService:
        def __init__(self, _db):
            pass

        async def backfill_recent(self, limit=1000, notify=False):
            captured["args"] = (limit, notify)
            return SimpleNamespace(scanned=3, created=2, existing=1, notified=0, failed=0, skipped=2, items=[])

    monkeypatch.setattr(subscription_routes, "SubscriptionMatchService", FakeSubscriptionMatchService)

    response = await client.post("/api/v1/subscriptions/matches/rebuild", params={"limit": 50, "notify": "false"})
    body = response.json()

    assert response.status_code == 200
    assert captured["args"] == (50, False)
    assert body == {
        "scanned": 3,
        "created": 2,
        "existing": 1,
        "notified": 0,
        "failed": 0,
        "skipped": 2,
        "items": [],
    }


@pytest.mark.asyncio
async def test_search_tenders_contract_with_mocked_search(client: AsyncClient, monkeypatch) -> None:
    captured = {}

    async def fake_search_tenders(_db, **kwargs):
        captured.update(kwargs)
        return SimpleNamespace(
            items=[SimpleNamespace(**tender_payload())],
            total=1,
            highlights={"tender-1": {"title": ["Display <em>notice</em>"]}},
            aggregations={"region_name": [{"key": "Shanghai", "count": 1}]},
        )

    monkeypatch.setattr(search_routes, "search_tenders", fake_search_tenders)

    response = await client.get(
        "/api/v1/search/tenders",
        params={
            "q": "display",
            "favorite_only": "true",
            "created_from": "2026-05-12T00:00:00+08:00",
            "created_to": "2026-05-13T00:00:00+08:00",
            "page": "2",
            "page_size": "5",
        },
    )
    body = response.json()

    assert response.status_code == 200
    assert body["total"] == 1
    assert body["page"] == 2
    assert body["page_size"] == 5
    assert body["items"][0]["id"] == "tender-1"
    assert body["items"][0]["source_url_review_status"] == "unreviewed"
    assert body["items"][0]["source_url_review_state"] is None
    assert body["items"][0]["highlight"]["title"] == ["Display <em>notice</em>"]
    assert body["aggregations"]["region_name"] == [{"key": "Shanghai", "count": 1}]
    assert captured["q"] == "display"
    assert captured["favorite_only"] is True
    assert captured["created_from"].isoformat() == "2026-05-12T00:00:00+08:00"
    assert captured["created_to"].isoformat() == "2026-05-13T00:00:00+08:00"


@pytest.mark.asyncio
async def test_create_job_contract_with_mocked_service(client: AsyncClient, monkeypatch) -> None:
    now = datetime(2026, 5, 12, tzinfo=timezone.utc)

    class FakeJobService:
        async def create(self, payload):
            assert payload.kind == "collector"
            assert payload.source == "public"
            return JobRead(
                id="job-1",
                kind=payload.kind,
                status="pending",
                source=payload.source,
                pages=payload.pages,
                limit=payload.limit,
                params=payload.params,
                created_at=now,
                updated_at=now,
            )

    async def noop_run_job(_job_id: str) -> None:
        return None

    monkeypatch.setattr(job_routes, "JobService", lambda: FakeJobService())
    monkeypatch.setattr(job_routes, "run_job", noop_run_job)

    response = await client.post(
        "/api/v1/jobs",
        json={"kind": "collector", "source": "public", "pages": 1, "limit": 20},
    )
    body = response.json()

    assert response.status_code == 202
    assert body["id"] == "job-1"
    assert body["kind"] == "collector"
    assert body["status"] == "pending"
    assert body["source"] == "public"


@pytest.mark.asyncio
async def test_create_source_url_review_job_contract_with_mocked_service(client: AsyncClient, monkeypatch) -> None:
    now = datetime(2026, 5, 12, tzinfo=timezone.utc)

    class FakeJobService:
        async def create(self, payload):
            assert payload.kind == "source_url_review"
            assert payload.params["render_js"] is False
            return JobRead(
                id="job-source-url-review",
                kind=payload.kind,
                status="pending",
                source=payload.source,
                pages=payload.pages,
                limit=payload.limit,
                params=payload.params,
                created_at=now,
                updated_at=now,
            )

    async def noop_run_job(_job_id: str) -> None:
        return None

    monkeypatch.setattr(job_routes, "JobService", lambda: FakeJobService())
    monkeypatch.setattr(job_routes, "run_job", noop_run_job)

    response = await client.post(
        "/api/v1/jobs",
        json={"kind": "source_url_review", "pages": 1, "limit": 10, "params": {"render_js": False}},
    )
    body = response.json()

    assert response.status_code == 202
    assert body["id"] == "job-source-url-review"
    assert body["kind"] == "source_url_review"
    assert body["params"]["render_js"] is False


@pytest.mark.asyncio
async def test_accept_wechat_original_notice_candidate_contract(client: AsyncClient, monkeypatch) -> None:
    captured = {}

    class FakeWechatMpPublicImportService:
        async def accept_original_notice_candidate(self, _db, link_id, candidate_id, payload):
            captured["link_id"] = link_id
            captured["candidate_id"] = candidate_id
            captured["payload"] = payload
            return WechatMpPublicImportResponse(total=1, ingested=1, items=[])

    monkeypatch.setattr(wechat_routes, "WechatMpPublicImportService", lambda: FakeWechatMpPublicImportService())

    response = await client.post(
        "/api/v1/wechat-mp/public-links/link-1/original-candidates/candidate-1/accept",
        json={"selected_by": "tester", "reingest": True},
    )
    body = response.json()

    assert response.status_code == 200
    assert body["ingested"] == 1
    assert captured["link_id"] == "link-1"
    assert captured["candidate_id"] == "candidate-1"
    assert captured["payload"].selected_by == "tester"


@pytest.mark.asyncio
async def test_sync_public_wechat_source_contract(client: AsyncClient, monkeypatch) -> None:
    captured = {}

    class FakeWechatMpPublicImportService:
        async def sync_source(self, _db, source_id, payload):
            captured["source_id"] = source_id
            captured["payload"] = payload
            return WechatMpPublicImportResponse(total=2, ingested=1, failed=1, items=[])

    monkeypatch.setattr(wechat_routes, "WechatMpPublicImportService", lambda: FakeWechatMpPublicImportService())

    response = await client.post(
        "/api/v1/wechat-mp/public-sources/source-1/sync",
        json={"statuses": ["pending", "failed"], "limit": 100, "include_ingested": False},
    )
    body = response.json()

    assert response.status_code == 200
    assert body["total"] == 2
    assert body["ingested"] == 1
    assert captured["source_id"] == "source-1"
    assert captured["payload"].statuses == ["pending", "failed"]
    assert captured["payload"].limit == 100
    assert captured["payload"].include_ingested is False


@pytest.mark.asyncio
async def test_list_public_wechat_links_contract_uses_server_pagination(client: AsyncClient, monkeypatch) -> None:
    captured = {}

    class FakeWechatMpPublicImportService:
        async def list_links(self, _db, **kwargs):
            captured.update(kwargs)
            return WechatMpArticleLinkList(items=[], total=241, page=4, page_size=50)

    monkeypatch.setattr(wechat_routes, "WechatMpPublicImportService", lambda: FakeWechatMpPublicImportService())

    response = await client.get(
        "/api/v1/wechat-mp/public-links",
        params={"status": "failed", "page": 4, "page_size": 50},
    )
    body = response.json()

    assert response.status_code == 200
    assert captured["status"] == "failed"
    assert captured["page"] == 4
    assert captured["page_size"] == 50
    assert body["total"] == 241
    assert body["page"] == 4
    assert body["page_size"] == 50


@pytest.mark.asyncio
async def test_list_discovered_sources_contract_uses_server_pagination(client: AsyncClient, monkeypatch) -> None:
    captured = {}

    class FakeSourceDiscoveryService:
        async def list_candidates(self, _db, **kwargs):
            captured.update(kwargs)
            return DiscoveredSourceCandidateList(items=[], total=121, page=2, page_size=20)

    monkeypatch.setattr(wechat_routes, "SourceDiscoveryService", lambda: FakeSourceDiscoveryService())

    response = await client.get(
        "/api/v1/wechat-mp/discovered-sources",
        params={"status": "pending_review", "page": 2, "page_size": 20},
    )
    body = response.json()

    assert response.status_code == 200
    assert captured["status"] == "pending_review"
    assert captured["page"] == 2
    assert captured["page_size"] == 20
    assert body["total"] == 121
    assert body["page"] == 2
    assert body["page_size"] == 20


@pytest.mark.asyncio
async def test_list_source_url_review_contract_uses_server_pagination(client: AsyncClient, monkeypatch) -> None:
    captured = {}

    class FakeSourceUrlReviewService:
        def __init__(self, _db):
            pass

        async def list_reviews(self, **kwargs):
            captured.update(kwargs)
            return SourceUrlReviewList(
                items=[source_review_read()],
                total=632,
                page=3,
                page_size=50,
                summary={"pending": 632, "needs_render": 122},
            )

    monkeypatch.setattr(maintenance_routes, "SourceUrlReviewService", FakeSourceUrlReviewService)

    response = await client.get(
        "/api/v1/maintenance/source-url-reviews",
        params={"review_status": "pending", "page": 3, "page_size": 50},
    )
    body = response.json()

    assert response.status_code == 200
    assert captured["review_status"] == "pending"
    assert captured["page"] == 3
    assert captured["page_size"] == 50
    assert body["total"] == 632
    assert body["page"] == 3
    assert body["page_size"] == 50
    assert len(body["items"]) == 1


@pytest.mark.asyncio
async def test_run_source_url_review_contract(client: AsyncClient, monkeypatch) -> None:
    captured = {}

    class FakeSourceUrlReviewService:
        def __init__(self, _db):
            pass

        async def run(self, payload):
            captured["payload"] = payload
            return SourceUrlReviewRunRead(scanned=2, valid=1, invalid_source_url=1, items=[])

    monkeypatch.setattr(maintenance_routes, "SourceUrlReviewService", FakeSourceUrlReviewService)

    response = await client.post(
        "/api/v1/maintenance/source-url-reviews/run",
        json={"limit": 2, "render_js": False},
    )
    body = response.json()

    assert response.status_code == 200
    assert body["scanned"] == 2
    assert body["valid"] == 1
    assert body["invalid_source_url"] == 1
    assert captured["payload"].limit == 2
    assert captured["payload"].render_js is False


@pytest.mark.asyncio
async def test_run_source_url_render_queue_contract(client: AsyncClient, monkeypatch) -> None:
    captured = {}

    class FakeSourceUrlReviewService:
        def __init__(self, _db):
            pass

        async def run(self, payload):
            captured["payload"] = payload
            return SourceUrlReviewRunRead(scanned=1, valid=1, items=[])

    monkeypatch.setattr(maintenance_routes, "SourceUrlReviewService", FakeSourceUrlReviewService)

    response = await client.post(
        "/api/v1/maintenance/source-url-reviews/run",
        json={"limit": 10, "render_js": True, "status": "needs_render", "review_status": "pending"},
    )
    body = response.json()

    assert response.status_code == 200
    assert body["scanned"] == 1
    assert captured["payload"].status == "needs_render"
    assert captured["payload"].review_status == "pending"
    assert captured["payload"].render_js is True


@pytest.mark.asyncio
async def test_discover_source_url_candidates_contract(client: AsyncClient, monkeypatch) -> None:
    captured = {}

    class FakeSourceUrlReviewService:
        def __init__(self, _db):
            pass

        async def discover_candidates(self, payload):
            captured["payload"] = payload
            return SourceUrlReviewCandidateRunRead(scanned=1, with_candidates=1, items=[source_review_read()])

    monkeypatch.setattr(maintenance_routes, "SourceUrlReviewService", FakeSourceUrlReviewService)

    response = await client.post(
        "/api/v1/maintenance/source-url-reviews/discover-candidates",
        json={"limit": 5, "status": "invalid_source_url", "review_status": "pending"},
    )
    body = response.json()

    assert response.status_code == 200
    assert body["scanned"] == 1
    assert body["with_candidates"] == 1
    assert body["items"][0]["candidates"][0]["validation_status"] == "accepted"
    assert captured["payload"].status == "invalid_source_url"
    assert captured["payload"].review_status == "pending"


@pytest.mark.asyncio
async def test_discover_one_source_url_candidate_contract(client: AsyncClient, monkeypatch) -> None:
    captured = {}

    class FakeSourceUrlReviewService:
        def __init__(self, _db):
            pass

        async def discover_candidates_for_review_id(self, review_id):
            captured["review_id"] = review_id
            return source_review_read(id=review_id)

    monkeypatch.setattr(maintenance_routes, "SourceUrlReviewService", FakeSourceUrlReviewService)

    response = await client.post("/api/v1/maintenance/source-url-reviews/review-1/discover-candidates")
    body = response.json()

    assert response.status_code == 200
    assert body["id"] == "review-1"
    assert body["candidates"][0]["url"] == "https://example.test/notices/1"
    assert captured["review_id"] == "review-1"


@pytest.mark.asyncio
async def test_run_data_quality_review_contract(client: AsyncClient, monkeypatch) -> None:
    captured = {}

    class FakeDataQualityReviewService:
        def __init__(self, _db):
            pass

        async def run(self, payload):
            captured["payload"] = payload
            return DataQualityReviewRunRead(scanned=3, valid=2, needs_review=1, issues=2, items=[])

    monkeypatch.setattr(maintenance_routes, "DataQualityReviewService", FakeDataQualityReviewService)

    response = await client.post(
        "/api/v1/maintenance/data-quality-reviews/run",
        json={"limit": 3},
    )
    body = response.json()

    assert response.status_code == 200
    assert body["scanned"] == 3
    assert body["needs_review"] == 1
    assert body["issues"] == 2
    assert captured["payload"].limit == 3


@pytest.mark.asyncio
async def test_search_rejects_invalid_pagination_contract(client: AsyncClient) -> None:
    response = await client.get("/api/v1/search/tenders", params={"page": 0})

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_search_rejects_invalid_scope_contract(client: AsyncClient) -> None:
    response = await client.get("/api/v1/search/tenders", params={"scope": "unsafe"})

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_scheduler_worker_status_contract(client: AsyncClient, monkeypatch) -> None:
    async def fake_status():
        return SchedulerWorkerStatus(
            status="ok",
            is_stale=False,
            stale_after_seconds=180,
            worker_id="worker-1",
            last_tick_created=1,
            last_tick_retried=0,
            last_tick_refreshed=2,
            message="调度 worker 正常上报心跳。",
        )

    monkeypatch.setattr(schedule_routes, "get_scheduler_worker_status", fake_status)

    response = await client.get("/api/v1/schedules/worker-status")
    body = response.json()

    assert response.status_code == 200
    assert body["status"] == "ok"
    assert body["is_stale"] is False
    assert body["last_tick_created"] == 1


@pytest.mark.asyncio
async def test_schedule_summary_contract(client: AsyncClient, monkeypatch) -> None:
    class FakeScheduleService:
        def __init__(self, _db):
            pass

        async def summary(self):
            return ScheduleSummary(
                total=5,
                active=4,
                paused=1,
                due_now=2,
                running=1,
                failed=1,
                recent_total=10,
                recent_success=9,
                recent_failed=1,
                recent_success_rate=90.0,
            )

    monkeypatch.setattr(schedule_routes, "ScheduleService", FakeScheduleService)

    response = await client.get("/api/v1/schedules/summary")
    body = response.json()

    assert response.status_code == 200
    assert body["active"] == 4
    assert body["due_now"] == 2
    assert body["recent_success_rate"] == 90.0


@pytest.mark.asyncio
async def test_create_source_url_review_schedule_contract(client: AsyncClient, monkeypatch) -> None:
    captured = {}
    now = datetime(2026, 5, 14, tzinfo=timezone.utc)

    class FakeScheduleService:
        def __init__(self, _db):
            pass

        async def create(self, payload):
            captured["payload"] = payload
            return SimpleNamespace(
                id="schedule-render",
                name=payload.name,
                kind=payload.kind,
                source=payload.source,
                pages=payload.pages,
                limit=payload.limit,
                params=payload.params,
                status=payload.status,
                schedule_type=payload.schedule_type,
                daily_time=payload.daily_time,
                interval_minutes=payload.interval_minutes,
                timezone=payload.timezone,
                max_retries=payload.max_retries,
                retry_count=0,
                next_run_at=now,
                last_run_at=None,
                last_job_id=None,
                last_status=None,
                last_error=None,
                created_at=now,
                updated_at=now,
            )

    monkeypatch.setattr(schedule_routes, "ScheduleService", FakeScheduleService)

    response = await client.post(
        "/api/v1/schedules",
        json={
            "name": "每日浏览器复核源链接",
            "kind": "source_url_review",
            "limit": 20,
            "params": {"render_js": True, "status": "needs_render", "review_status": "pending"},
            "schedule_type": "daily",
            "daily_time": "10:00",
            "timezone": "Asia/Shanghai",
        },
    )
    body = response.json()

    assert response.status_code == 201
    assert captured["payload"].kind == "source_url_review"
    assert captured["payload"].params["status"] == "needs_render"
    assert body["kind"] == "source_url_review"
    assert body["params"]["render_js"] is True


@pytest.mark.asyncio
async def test_scheduler_tick_rejects_invalid_due_limit_contract(client: AsyncClient) -> None:
    response = await client.post("/api/v1/schedules/tick", params={"due_limit": 0})

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_source_run_rejects_out_of_range_limit_contract(client: AsyncClient) -> None:
    response = await client.post("/api/v1/sources/source-1/run", params={"limit": 101})

    assert response.status_code == 422
