from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.services.dashboard_service import DashboardService, calculate_source_health_rate, today_window_utc


def test_today_window_uses_shanghai_calendar_day() -> None:
    start, end = today_window_utc(datetime(2026, 5, 12, 18, 30, tzinfo=timezone.utc))

    assert start.isoformat() == "2026-05-12T16:00:00+00:00"
    assert end.isoformat() == "2026-05-13T16:00:00+00:00"


def test_source_health_rate_counts_recent_operational_risks() -> None:
    assert calculate_source_health_rate(total_sources=50, issue_count=5) == 90.0
    assert calculate_source_health_rate(total_sources=3, issue_count=8) == 0.0
    assert calculate_source_health_rate(total_sources=0, issue_count=1) == 100.0


@pytest.mark.asyncio
async def test_dashboard_summary_uses_lightweight_confirmed_queries() -> None:
    class FakeResult:
        def __init__(self, scalar=0, rows=None, scalars=None):
            self._scalar = scalar
            self._rows = rows or []
            self._scalars = scalars or []

        def scalar_one(self):
            return self._scalar

        def all(self):
            return self._rows

        def scalars(self):
            return SimpleNamespace(all=lambda: self._scalars)

    class FakeDb:
        def __init__(self):
            self.calls = 0
            self.statements = []

        async def execute(self, stmt):
            self.calls += 1
            self.statements.append(str(stmt))
            scalar_values = {
                1: 123,
                2: 1212,
                3: 12,
                4: 579,
            }
            if self.calls <= 14:
                return FakeResult(scalar=scalar_values.get(self.calls, 0))
            if self.calls == 15:
                return FakeResult(scalars=[])
            if self.calls == 16:
                return FakeResult(rows=[("public", 3)])
            if self.calls == 17:
                return FakeResult(rows=[("Guangdong", 10)])
            return FakeResult(rows=[(["construction", "engineering"],), (["construction"],)])

    db = FakeDb()

    summary = await DashboardService(db).summary()

    assert summary.today_new_tenders == 123
    assert summary.total_tenders == 1212
    assert summary.total_sources == 12
    assert summary.active_opportunities == 579
    assert summary.source_type_distribution[0].name == "public"
    assert summary.region_distribution[0].name == "Guangdong"
    assert summary.industry_distribution[0].name == "construction"
    assert not any("page_size" in stmt or "search_tenders" in stmt for stmt in db.statements)
