from datetime import datetime, timedelta, timezone
from typing import Iterable

from collector.connectors.base import FetchContext, RawTender


class MockTenderConnector:
    name = "mock"
    default_source_name = "Mock 数据源"
    default_base_url = "https://example.com/tenders"

    async def fetch(self, context: FetchContext) -> Iterable[RawTender]:
        now = datetime.now(timezone.utc)
        return [
            RawTender(
                source_id=context.source_id,
                source_name=context.source_name,
                source_url=f"{context.base_url.rstrip('/')}/notice/202605090001",
                title="某企业数据中台建设项目招标公告",
                announcement_type="招标公告",
                procurement_method="公开招标",
                buyer_name="某集团有限公司",
                agency_name="某招标代理有限公司",
                region_name="上海市",
                industry_tags=["信息化", "数据平台"],
                keywords=["数据中台", "系统建设"],
                publish_time=now,
                bid_deadline=now + timedelta(days=18),
                status="报名中",
                raw_content="某企业数据中台建设项目招标公告，预算金额 500 万元，欢迎符合条件的供应商投标。",
            ),
            RawTender(
                source_id=context.source_id,
                source_name=context.source_name,
                source_url=f"{context.base_url.rstrip('/')}/notice/202605090002",
                title="智慧园区设备采购项目竞争性磋商公告",
                announcement_type="采购公告",
                procurement_method="竞争性磋商",
                buyer_name="某产业园管理委员会",
                region_name="广东省深圳市",
                industry_tags=["智慧园区", "设备"],
                keywords=["园区", "设备采购"],
                publish_time=now,
                bid_deadline=now + timedelta(days=10),
                status="报名中",
                raw_content="智慧园区设备采购项目竞争性磋商公告，供应商需具备相关项目实施经验。",
            ),
        ]
