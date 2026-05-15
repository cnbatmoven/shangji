from app.services.schedule_service import DEFAULT_SCHEDULES
from datetime import datetime, timezone
from types import SimpleNamespace

from app.services.schedule_service import ScheduleService, job_duration_seconds, summarize_job_result, success_rate, utc_now
from sqlalchemy.dialects import postgresql


def test_default_schedules_include_browser_render_review_queue():
    render_task = next(item for item in DEFAULT_SCHEDULES if item.kind == "source_url_review")

    assert render_task.name == "每日浏览器复核源链接"
    assert render_task.limit == 20
    assert render_task.params == {"render_js": True, "status": "needs_render", "review_status": "pending"}


def test_default_schedules_do_not_expose_data_quality_review_task():
    assert all(item.kind != "data_quality_review" for item in DEFAULT_SCHEDULES)


def test_due_job_query_uses_skip_locked_to_avoid_duplicate_ticks():
    now = utc_now()
    stmt = (
        ScheduleService(object())
        ._due_tasks_statement(now, limit=20)
        .compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True})
    )

    assert "FOR UPDATE SKIP LOCKED" in str(stmt)
    assert "source_url_review" not in str(stmt)
    assert "data_quality_review" in str(stmt)


def test_retry_query_uses_skip_locked_to_avoid_duplicate_retries():
    stmt = (
        ScheduleService(object())
        ._retry_failed_tasks_statement()
        .compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True})
    )

    assert "FOR UPDATE SKIP LOCKED" in str(stmt)
    assert "source_url_review" not in str(stmt)
    assert "data_quality_review" in str(stmt)


def test_schedule_success_rate_is_empty_safe():
    assert success_rate(0, 0) == 100.0
    assert success_rate(10, 2) == 80.0
    assert success_rate(10, 99) == 0.0


def test_schedule_run_log_result_summary_keeps_operational_counts():
    assert summarize_job_result({"total_ingested": 3, "failed": 1, "items": [{}, {}], "ignored": "x"}) == {
        "total_ingested": 3,
        "failed": 1,
        "items": 2,
    }


def test_schedule_job_duration_seconds():
    started = datetime(2026, 5, 14, 1, 0, 0, tzinfo=timezone.utc)
    finished = datetime(2026, 5, 14, 1, 0, 2, 250000, tzinfo=timezone.utc)

    assert job_duration_seconds(SimpleNamespace(started_at=started, finished_at=finished)) == 2.25
