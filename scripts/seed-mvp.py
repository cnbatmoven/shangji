import json
import os
import sys
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


API_BASE_URL = os.environ.get("API_BASE_URL", "http://127.0.0.1:8020/api/v1")


def internal_api_token() -> str:
    return (
        os.environ.get("INTERNAL_API_TOKEN")
        or os.environ.get("API_TOKEN")
        or os.environ.get("SECURITY_ADMIN_API_KEY")
        or os.environ.get("SECURITY_OPERATOR_API_KEY")
        or ""
    ).strip()


def request(path: str, method: str = "GET", payload: Optional[Dict[str, Any]] = None) -> Any:
    data = None
    headers = {"Content-Type": "application/json"}
    token = internal_api_token()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = Request(f"{API_BASE_URL}{path}", data=data, headers=headers, method=method)
    with urlopen(req, timeout=20) as response:
        if response.status == 204:
            return None
        return json.loads(response.read().decode("utf-8"))


def get_existing_sources() -> Dict[str, Dict[str, Any]]:
    return {item["name"]: item for item in request("/sources")}


def get_existing_subscriptions() -> Dict[str, Dict[str, Any]]:
    return {item["name"]: item for item in request("/subscriptions")}


def create_source_if_missing(existing: Dict[str, Dict[str, Any]], payload: Dict[str, Any]) -> Dict[str, Any]:
    if payload["name"] in existing:
        return existing[payload["name"]]
    created = request("/sources", "POST", payload)
    existing[payload["name"]] = created
    return created


def main() -> None:
    now = datetime.now(timezone.utc)
    sources = [
        ("中国政府采购网", "government", "https://www.ccgp.gov.cn/", "全国", "综合", 1),
        ("全国公共资源交易平台", "official", "https://www.ggzy.gov.cn/", "全国", "综合", 1),
        ("中国招标投标公共服务平台", "official", "https://www.cebpubservice.com/", "全国", "工程", 1),
        ("中央政府采购网", "government", "https://www.zycg.gov.cn/", "全国", "综合", 1),
        ("上海市公共资源交易平台", "official", "https://www.shggzy.com/", "上海市", "综合", 2),
        ("广东省公共资源交易平台", "official", "https://ygp.gdzwfw.gov.cn/", "广东省", "综合", 2),
        ("江苏省公共资源交易平台", "official", "https://jsggzy.jszwfw.gov.cn/", "江苏省", "综合", 2),
        ("国家电网电子商务平台", "enterprise", "https://ecp.sgcc.com.cn/", "全国", "电力", 3),
        ("中国移动采购与招标网", "enterprise", "https://b2b.10086.cn/", "全国", "通信", 3),
        ("中招国际招标有限公司", "agency", "https://www.cntcitc.com.cn/", "全国", "代理", 4),
    ]

    existing_sources = get_existing_sources()
    created_sources: Dict[str, Dict[str, Any]] = {}
    for name, source_type, url, region, industry, priority in sources:
        created_sources[name] = create_source_if_missing(
            existing_sources,
            {
                "name": name,
                "source_type": source_type,
                "base_url": url,
                "region": region,
                "industry": industry,
                "priority": priority,
                "status": "active",
                "auth_required": False,
                "auth_basis": "公开页面",
                "owner": "数据运营",
                "compliance_status": "confirmed",
                "crawl_interval_minutes": 120 if priority <= 2 else 240,
                "notes": "MVP 种子来源",
            },
        )

    tender_payloads: List[Dict[str, Any]] = [
        {
            "source": "中国政府采购网",
            "source_url": "https://www.ccgp.gov.cn/mvp/notices/202605090001",
            "title": "某市政务数据中台建设项目公开招标公告",
            "announcement_type": "招标公告",
            "procurement_method": "公开招标",
            "buyer_name": "某市大数据管理局",
            "agency_name": "中招国际招标有限公司",
            "region_name": "上海市",
            "industry_tags": ["信息化", "数据平台"],
            "keywords": ["数据中台", "数据治理"],
            "budget_amount": "5200000",
            "publish_time": now.isoformat(),
            "bid_deadline": (now + timedelta(days=18)).isoformat(),
            "status": "报名中",
            "raw_content": "某市政务数据中台建设项目公开招标公告，预算金额 520 万元，建设内容包括数据治理、数据交换和统一门户。",
        },
        {
            "source": "广东省公共资源交易平台",
            "source_url": "https://ygp.gdzwfw.gov.cn/mvp/notices/202605090002",
            "title": "智慧园区物联网设备采购项目竞争性磋商公告",
            "announcement_type": "采购公告",
            "procurement_method": "竞争性磋商",
            "buyer_name": "深圳某产业园管理委员会",
            "region_name": "广东省深圳市",
            "industry_tags": ["智慧园区", "物联网"],
            "keywords": ["智慧园区", "设备采购"],
            "budget_amount": "1800000",
            "publish_time": now.isoformat(),
            "bid_deadline": (now + timedelta(days=10)).isoformat(),
            "status": "报名中",
            "raw_content": "智慧园区物联网设备采购项目竞争性磋商公告，采购内容包括传感器、边缘网关和管理平台。",
        },
        {
            "source": "国家电网电子商务平台",
            "source_url": "https://ecp.sgcc.com.cn/mvp/notices/202605090003",
            "title": "配电网智能巡检平台服务招标公告",
            "announcement_type": "招标公告",
            "procurement_method": "公开招标",
            "buyer_name": "某省电力有限公司",
            "region_name": "江苏省",
            "industry_tags": ["电力", "巡检平台"],
            "keywords": ["智能巡检", "电力平台"],
            "budget_amount": "3600000",
            "publish_time": now.isoformat(),
            "bid_deadline": (now + timedelta(days=21)).isoformat(),
            "status": "报名中",
            "raw_content": "配电网智能巡检平台服务招标公告，项目包含巡检数据采集、缺陷识别和移动端应用。",
        },
        {
            "source": "中国移动采购与招标网",
            "source_url": "https://b2b.10086.cn/mvp/notices/202605090004",
            "title": "客户运营分析系统软件开发比选公告",
            "announcement_type": "采购公告",
            "procurement_method": "比选",
            "buyer_name": "中国移动某分公司",
            "region_name": "浙江省",
            "industry_tags": ["通信", "数据分析"],
            "keywords": ["客户运营", "分析系统"],
            "budget_amount": "950000",
            "publish_time": now.isoformat(),
            "bid_deadline": (now + timedelta(days=7)).isoformat(),
            "status": "报名中",
            "raw_content": "客户运营分析系统软件开发比选公告，要求供应商具备数据分析和运营支撑系统交付经验。",
        },
    ]

    for tender in tender_payloads:
        source = created_sources[tender.pop("source")]
        request(
            "/tenders",
            "POST",
            {
                "source_id": source["id"],
                "source_name": source["name"],
                "currency": "CNY",
                "attachments": [
                    {
                        "source_url": f"{tender['source_url']}/files/tender.pdf",
                        "file_name": "招标文件.pdf",
                        "file_type": "pdf",
                    }
                ],
                "events": [
                    {
                        "event_type": "发布",
                        "event_title": tender["title"],
                        "event_time": tender["publish_time"],
                        "source_url": tender["source_url"],
                    }
                ],
                **tender,
            },
        )

    existing_subscriptions = get_existing_subscriptions()
    subscriptions = [
        {
            "name": "数据平台相关项目",
            "owner_department": "销售一部",
            "owner_user": "张三",
            "match_mode": "any",
            "keywords": ["数据中台", "数据治理", "数据分析"],
            "excluded_keywords": ["物业", "保洁"],
            "regions": ["上海市", "浙江省"],
            "source_types": ["government", "official", "enterprise"],
            "announcement_types": ["招标公告", "采购公告"],
            "channels": ["企微", "邮件"],
            "status": "active",
        },
        {
            "name": "智慧园区设备机会",
            "owner_department": "解决方案部",
            "owner_user": "李四",
            "match_mode": "any",
            "keywords": ["智慧园区", "物联网"],
            "excluded_keywords": [],
            "regions": ["广东省深圳市"],
            "source_types": ["official", "government"],
            "announcement_types": ["采购公告", "招标公告"],
            "channels": ["飞书"],
            "status": "active",
        },
    ]
    for subscription in subscriptions:
        if subscription["name"] not in existing_subscriptions:
            request("/subscriptions", "POST", subscription)

    print("MVP seed data created.")


if __name__ == "__main__":
    try:
        main()
    except (HTTPError, URLError, TimeoutError) as exc:
        print(f"Seed failed: {exc}", file=sys.stderr)
        print("Please start backend first: uvicorn app.main:app --reload --host 127.0.0.1 --port 8010", file=sys.stderr)
        sys.exit(1)
