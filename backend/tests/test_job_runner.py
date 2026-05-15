from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from app.schemas.job import JobRead
from app.services import job_runner
from app.services.job_runner import quality_review_limit, run_implicit_quality_reviews


def test_quality_review_limit_uses_changed_rows_first():
    assert quality_review_limit({"total_ingested": 18, "total_updated": 9}, default_limit=20) == 27


def test_quality_review_limit_has_floor_and_ceiling():
    assert quality_review_limit({"total_ingested": 0}, default_limit=5) == 20
    assert quality_review_limit({"total_ingested": 120, "total_updated": 30}, default_limit=20) == 100


@pytest.mark.asyncio
async def test_implicit_quality_reviews_keep_evidence_when_one_check_fails(monkeypatch):
    class FakeDataQualityReviewService:
        def __init__(self, _db):
            pass

        async def run(self, _request):
            raise RuntimeError("quality unavailable")

    class FakeSourceUrlRun:
        def model_dump(self, mode="json"):
            return {"scanned": 1, "valid": 1}

    class FakeSourceUrlReviewService:
        def __init__(self, _db):
            pass

        async def run(self, request):
            assert request.limit == 20
            assert request.render_js is False
            return FakeSourceUrlRun()

    monkeypatch.setattr("app.services.job_runner.DataQualityReviewService", FakeDataQualityReviewService)
    monkeypatch.setattr("app.services.job_runner.SourceUrlReviewService", FakeSourceUrlReviewService)

    result = await run_implicit_quality_reviews(db=object(), limit=20)

    assert result["data_quality_error"] == "quality unavailable"
    assert result["source_url"] == {"scanned": 1, "valid": 1}


@pytest.mark.asyncio
async def test_wechat_job_uses_runtime_api_base_url_when_schedule_params_are_empty(monkeypatch):
    captured = {}
    finished = {}

    class FakeJobService:
        def __init__(self):
            now = datetime.now(timezone.utc)
            self.job = JobRead(
                id="job-wechat",
                kind="wechat_mp",
                status="pending",
                pages=1,
                limit=20,
                params={},
                created_at=now,
                updated_at=now,
            )

        async def get(self, _job_id):
            return self.job

        async def mark_running(self, _job_id):
            self.job.status = "running"
            return self.job

        async def finish(self, job_id, status, result):
            finished["job_id"] = job_id
            finished["status"] = status
            finished["result"] = result
            self.job.status = status
            self.job.result = result
            return self.job

        async def fail(self, job_id, error):
            raise AssertionError(f"wechat job should not fail: {job_id} {error}")

    class FakeWechatMpService:
        async def run_sync(self, api_base_url=""):
            captured["api_base_url"] = api_base_url

            class Result:
                def model_dump(self):
                    return {"accounts": 0, "total_fetched": 0, "total_ingested": 0, "items": []}

            return Result()

    monkeypatch.setattr(job_runner, "JobService", FakeJobService)
    monkeypatch.setattr(job_runner, "WechatMpService", FakeWechatMpService)
    monkeypatch.setattr(job_runner, "get_settings", lambda: SimpleNamespace(api_base_url="http://backend:8000/api/v1"))

    async def fake_quality_reviews(*args, **kwargs):
        return {}

    monkeypatch.setattr(job_runner, "run_implicit_quality_reviews", fake_quality_reviews)

    await job_runner.run_job("job-wechat")

    assert captured["api_base_url"] == "http://backend:8000/api/v1"
    assert finished["status"] == "success"


@pytest.mark.asyncio
async def test_source_url_review_job_passes_render_queue_filters(monkeypatch):
    captured = {}
    finished = {}

    class FakeJobService:
        def __init__(self):
            now = datetime.now(timezone.utc)
            self.job = JobRead(
                id="job-source-render",
                kind="source_url_review",
                status="pending",
                pages=1,
                limit=12,
                params={"render_js": True, "status": "needs_render", "review_status": "pending"},
                created_at=now,
                updated_at=now,
            )

        async def get(self, _job_id):
            return self.job

        async def mark_running(self, _job_id):
            self.job.status = "running"
            return self.job

        async def finish(self, job_id, status, result):
            finished["job_id"] = job_id
            finished["status"] = status
            finished["result"] = result
            return self.job

        async def fail(self, job_id, error):
            raise AssertionError(f"source_url_review job should not fail: {job_id} {error}")

    class FakeAsyncSession:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, *_args):
            return False

    class FakeSourceUrlRun:
        def model_dump(self, mode="json"):
            return {"scanned": 1, "valid": 1}

    class FakeSourceUrlReviewService:
        def __init__(self, _db):
            pass

        async def run(self, request):
            captured["request"] = request
            return FakeSourceUrlRun()

    monkeypatch.setattr(job_runner, "JobService", FakeJobService)
    monkeypatch.setattr(job_runner, "AsyncSessionLocal", FakeAsyncSession)
    monkeypatch.setattr(job_runner, "SourceUrlReviewService", FakeSourceUrlReviewService)

    await job_runner.run_job("job-source-render")

    assert captured["request"].limit == 12
    assert captured["request"].render_js is True
    assert captured["request"].status == "needs_render"
    assert captured["request"].review_status == "pending"
    assert finished["status"] == "success"


@pytest.mark.asyncio
async def test_source_url_review_job_can_run_candidate_discovery(monkeypatch):
    captured = {}
    finished = {}

    class FakeJobService:
        def __init__(self):
            now = datetime.now(timezone.utc)
            self.job = JobRead(
                id="job-source-candidates",
                kind="source_url_review",
                status="pending",
                pages=1,
                limit=9,
                params={"action": "discover_candidates", "status": "invalid_source_url", "review_status": "pending"},
                created_at=now,
                updated_at=now,
            )

        async def get(self, _job_id):
            return self.job

        async def mark_running(self, _job_id):
            self.job.status = "running"
            return self.job

        async def finish(self, job_id, status, result):
            finished["job_id"] = job_id
            finished["status"] = status
            finished["result"] = result
            return self.job

        async def fail(self, job_id, error):
            raise AssertionError(f"source_url_review candidate job should not fail: {job_id} {error}")

    class FakeAsyncSession:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, *_args):
            return False

    class FakeCandidateRun:
        def model_dump(self, mode="json"):
            return {"scanned": 1, "with_candidates": 1, "no_candidates": 0, "items": []}

    class FakeSourceUrlReviewService:
        def __init__(self, _db):
            pass

        async def discover_candidates(self, request):
            captured["request"] = request
            return FakeCandidateRun()

    monkeypatch.setattr(job_runner, "JobService", FakeJobService)
    monkeypatch.setattr(job_runner, "AsyncSessionLocal", FakeAsyncSession)
    monkeypatch.setattr(job_runner, "SourceUrlReviewService", FakeSourceUrlReviewService)

    await job_runner.run_job("job-source-candidates")

    assert captured["request"].limit == 9
    assert captured["request"].status == "invalid_source_url"
    assert captured["request"].review_status == "pending"
    assert finished["status"] == "success"
    assert finished["result"]["with_candidates"] == 1
