import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

ROOT_DIR = Path(__file__).resolve().parents[3]
COLLECTOR_DIR = ROOT_DIR / "collector"
if str(COLLECTOR_DIR) not in sys.path:
    sys.path.insert(0, str(COLLECTOR_DIR))

from collector.connectors.base import FetchContext, RawTender  # noqa: E402
from collector.connectors.generic_html import GenericHtmlTenderConnector  # noqa: E402
from collector.connectors.rendered_browser import BrowserRenderedTenderConnector  # noqa: E402
from collector.pipelines.normalize import normalize_raw_tender  # noqa: E402
from collector.pipelines.quality import filter_normalized_tenders  # noqa: E402
from collector.registry import get_connector  # noqa: E402

from app.core.config import get_settings
from app.models.discovered_source_candidate import DiscoveredSourceCandidate
from app.models.source import TenderSource
from app.models.source_run_log import SourceRunLog
from app.repositories.source_repository import TenderSourceRepository
from app.schemas.collector import CollectorRunItem, CollectorRunRequest, CollectorRunResponse
from app.schemas.source import TenderSourceCreate
from app.schemas.tender import TenderCreate
from app.services.source_authorization_service import SourceAuthorizationService
from app.services.source_discovery_service import SourceDiscoveryService
from app.services.tender_service import TenderService


SOURCE_TYPES: Dict[str, str] = {
    "cebpub": "official",
    "ccgp": "government",
    "ggzy": "official",
    "ibrief": "commercial_lead",
    "yfbzb": "third_party",
    "zycg": "government",
    "zjggzy": "official",
    "jscgp": "government",
    "shggzy": "official",
    "gdggzy": "official",
    "jsggzy": "official",
    "cmcc": "enterprise",
    "sgcc": "enterprise",
    "cntcitc": "agency",
    "crpsz": "enterprise_sourcing",
}

INTERMEDIATE_SOURCE_DISCOVERY_CONNECTORS = {"ibrief", "yfbzb"}


def parse_bool(value: object) -> bool:
    return str(value).strip().lower() not in {"0", "false", "no", "off"}

SOURCE_META: Dict[str, Dict[str, object]] = {
    "ccgp": {
        "region": "全国",
        "industry": "政府采购",
        "auth_required": False,
        "auth_basis": "公开页面",
        "crawl_interval_minutes": 120,
        "notes": "官方公开源主动同步自动创建",
    },
    "cebpub": {
        "region": "全国",
        "industry": "招标投标",
        "auth_required": False,
        "auth_basis": "公开页面",
        "crawl_interval_minutes": 120,
        "notes": "中国招标投标公共服务平台公开公告列表同步",
    },
    "ggzy": {
        "region": "全国",
        "industry": "公共资源交易",
        "auth_required": False,
        "auth_basis": "公开页面",
        "crawl_interval_minutes": 120,
        "notes": "官方公开源主动同步自动创建",
    },
    "ibrief": {
        "region": "全国",
        "industry": "营销服务",
        "auth_required": False,
        "auth_basis": "游客可见公开页面",
        "crawl_interval_minutes": 180,
        "notes": "商业公共平台可见商机页同步；不抓取登录、会员、认证后内容",
    },
    "yfbzb": {
        "region": "全国",
        "industry": "商业标讯",
        "auth_required": False,
        "auth_basis": "PC 公开列表和公开详情可见；会员字段缺失时降级为空",
        "crawl_interval_minutes": 180,
        "access_config": {
            "connector_key": "yfbzb",
            "visibility": "public_list_partial_detail",
            "public_list_url": "https://www.yfbzb.com/search/invitedBidSearch?defaultSearch=true",
            "partial_detail_fields": ["联系人", "联系电话", "完整正文", "附件"],
        },
        "notes": "乙方宝公开列表无需登录可同步；详情中被会员保护或隐藏的字段保留为空，不触发登录授权。",
    },
    "zycg": {
        "region": "全国",
        "industry": "中央政府采购",
        "auth_required": False,
        "auth_basis": "公开页面",
        "crawl_interval_minutes": 120,
        "notes": "中央政府采购网公开采购公告同步",
    },
    "zjggzy": {
        "region": "浙江",
        "industry": "公共资源交易",
        "auth_required": False,
        "auth_basis": "公开页面/公开搜索接口",
        "crawl_interval_minutes": 120,
        "notes": "浙江省公共资源交易服务平台公开交易信息同步，覆盖政府采购、工程建设、国企采购等公开栏目",
    },
    "jscgp": {
        "region": "江苏",
        "industry": "政府采购",
        "auth_required": False,
        "auth_basis": "公开页面/公开首页接口",
        "crawl_interval_minutes": 120,
        "notes": "江苏政府采购网公开采购公告同步，避开验证码检索接口，仅使用首页公开列表和详情接口",
    },
    "shggzy": {
        "region": "\u4e0a\u6d77",
        "industry": "\u516c\u5171\u8d44\u6e90\u4ea4\u6613",
        "auth_required": False,
        "auth_basis": "\u516c\u5f00\u9875\u9762",
        "crawl_interval_minutes": 120,
        "notes": "\u4e0a\u6d77\u5e02\u516c\u5171\u8d44\u6e90\u4ea4\u6613\u5e73\u53f0\u516c\u5f00\u4ea4\u6613\u516c\u544a\u540c\u6b65",
    },
    "gdggzy": {
        "region": "\u5e7f\u4e1c",
        "industry": "\u516c\u5171\u8d44\u6e90\u4ea4\u6613",
        "auth_required": False,
        "auth_basis": "\u516c\u5f00\u641c\u7d22\u63a5\u53e3",
        "crawl_interval_minutes": 120,
        "notes": "\u5e7f\u4e1c\u7701\u516c\u5171\u8d44\u6e90\u4ea4\u6613\u5e73\u53f0\u516c\u5f00\u4ea4\u6613\u4fe1\u606f\u540c\u6b65",
    },
    "jsggzy": {
        "region": "\u6c5f\u82cf",
        "industry": "\u516c\u5171\u8d44\u6e90\u4ea4\u6613",
        "auth_required": False,
        "auth_basis": "\u516c\u5f00\u641c\u7d22\u63a5\u53e3",
        "crawl_interval_minutes": 120,
        "notes": "\u6c5f\u82cf\u7701\u516c\u5171\u8d44\u6e90\u4ea4\u6613\u5e73\u53f0\u516c\u5f00\u4ea4\u6613\u4fe1\u606f\u540c\u6b65",
    },
    "cmcc": {
        "region": "\u5168\u56fd",
        "industry": "\u4f01\u4e1a\u91c7\u8d2d",
        "auth_required": False,
        "auth_basis": "\u516c\u5f00\u91c7\u8d2d\u63a5\u53e3",
        "crawl_interval_minutes": 120,
        "notes": "\u4e2d\u56fd\u79fb\u52a8\u91c7\u8d2d\u4e0e\u62db\u6807\u7f51\u516c\u5f00\u516c\u544a\u540c\u6b65",
    },
    "sgcc": {
        "region": "\u5168\u56fd",
        "industry": "\u4f01\u4e1a\u91c7\u8d2d",
        "auth_required": False,
        "auth_basis": "\u516c\u5f00\u95e8\u6237\u63a5\u53e3",
        "crawl_interval_minutes": 120,
        "notes": "\u56fd\u5bb6\u7535\u7f51\u65b0\u4e00\u4ee3\u7535\u5b50\u5546\u52a1\u5e73\u53f0\u516c\u5f00\u62db\u6807\u516c\u544a\u540c\u6b65",
    },
    "cntcitc": {
        "region": "\u5168\u56fd",
        "industry": "\u62db\u6807\u4ee3\u7406",
        "auth_required": False,
        "auth_basis": "\u516c\u5f00\u9875\u9762",
        "crawl_interval_minutes": 120,
        "notes": "\u4e2d\u62db\u56fd\u9645\u62db\u6807\u6709\u9650\u516c\u53f8\u516c\u5f00\u62db\u6807\u516c\u544a\u540c\u6b65",
    },
    "crpsz": {
        "region": "全国",
        "industry": "企业采购",
        "auth_required": False,
        "auth_basis": "公开页面",
        "crawl_interval_minutes": 1440,
        "access_config": {"connector_key": "crpsz", "entry": "built_in_connector"},
        "notes": "华润守正采购交易平台公开公告同步",
    },
}


class CollectorService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.settings = get_settings()

    async def run(self, payload: CollectorRunRequest, job_id: Optional[str] = None) -> CollectorRunResponse:
        if payload.source == "public":
            source_names = [
                "ccgp",
                "ggzy",
                "cebpub",
                "zycg",
                "zjggzy",
                "jscgp",
                "shggzy",
                "gdggzy",
                "jsggzy",
                "cmcc",
                "sgcc",
                "cntcitc",
            ]
        elif payload.source == "commercial_visible":
            source_names = ["ibrief", "yfbzb"]
        else:
            source_names = [payload.source]
        results: List[CollectorRunItem] = []

        for source_name in source_names:
            results.append(await self._run_one(source_name, payload, job_id=job_id))

        return CollectorRunResponse(
            items=results,
            total_fetched=sum(item.fetched for item in results),
            total_ingested=sum(item.ingested for item in results),
            total_updated=sum(item.updated for item in results),
            total_skipped=sum(item.skipped for item in results),
        )

    async def run_source(self, source_id: str, limit: int = 20, pages: int = 1) -> CollectorRunResponse:
        result = await self.db.execute(select(TenderSource).where(TenderSource.id == source_id))
        source = result.scalar_one_or_none()
        if source is None:
            raise ValueError("数据源不存在")
        payload = CollectorRunRequest(source="ccgp", limit=limit, pages=pages)
        item = await self._run_existing_source(source, payload)
        return CollectorRunResponse(
            items=[item],
            total_fetched=item.fetched,
            total_ingested=item.ingested,
            total_updated=item.updated,
            total_skipped=item.skipped,
        )

    async def _run_one(
        self, source_name: str, payload: CollectorRunRequest, job_id: Optional[str] = None
    ) -> CollectorRunItem:
        connector = get_connector(source_name)
        source = await self._ensure_source(
            name=connector.default_source_name,
            source_type=SOURCE_TYPES.get(source_name, "official"),
            base_url=connector.default_base_url,
            source_name=source_name,
        )
        source_id = source.id
        source_display_name = source.name
        return await self._run_with_connector(connector, source, source_name, payload, job_id=job_id)

    async def _run_existing_source(self, source: TenderSource, payload: CollectorRunRequest) -> CollectorRunItem:
        connector, source_key = self._connector_for_source(source)
        return await self._run_with_connector(connector, source, source_key, payload, job_id=None)

    async def _run_with_connector(
        self,
        connector,
        source: TenderSource,
        source_key: str,
        payload: CollectorRunRequest,
        job_id: Optional[str] = None,
    ) -> CollectorRunItem:
        source_id = source.id
        source_display_name = source.name
        metadata = {"pages": str(payload.pages), "limit": str(payload.limit)}
        self._attach_incremental_metadata(metadata, source)
        self._attach_tls_metadata(metadata, source)
        auth_payload = await self._authorization_payload(source)
        if auth_payload is None and (source.auth_required or source.access_mode == "authorized_account"):
            return await self._record_authorization_blocked(source, source_key, job_id)
        self._attach_authorization_metadata(metadata, auth_payload)

        try:
            raw_items = list(await connector.fetch(
                FetchContext(
                    source_id=source.id,
                    source_name=source.name,
                    base_url=source.base_url,
                    user_agent=self.settings.collector_user_agent,
                    timeout_seconds=self.settings.collector_default_timeout_seconds,
                    metadata=metadata,
                )
            ))
            incremental_items, cursor_skipped = self._filter_incremental_raw_items(raw_items, source)
            normalized = [normalize_raw_tender(item) for item in incremental_items]
            accepted, skip_reasons = filter_normalized_tenders(normalized)
            if cursor_skipped:
                skip_reasons["incremental_cursor"] = skip_reasons.get("incremental_cursor", 0) + cursor_skipped
            tender_service = TenderService(self.db)
            created_count = 0
            updated_count = 0
            source_discovery_candidates = 0
            source_discovery_failures = 0
            discover_intermediate_sources = self._should_discover_origin_for_intermediate_source(source, source_key)
            source_discovery_service = SourceDiscoveryService() if discover_intermediate_sources else None
            for item in accepted:
                result = await tender_service.ingest_with_status(TenderCreate(**item))
                if result.created:
                    created_count += 1
                else:
                    updated_count += 1
                should_discover_tender = (
                    source_discovery_service is not None
                    and (result.created or not await self._has_origin_discovery_for_tender(source, result.tender))
                )
                if should_discover_tender:
                    try:
                        candidates = await source_discovery_service.discover_from_intermediate_tender(
                            self.db,
                            result.tender,
                            source,
                        )
                        source_discovery_candidates += len(candidates)
                    except Exception:
                        source_discovery_failures += 1
                        await self.db.rollback()
            if source_discovery_failures:
                skip_reasons["source_discovery_failed"] = (
                    skip_reasons.get("source_discovery_failed", 0) + source_discovery_failures
                )
            self._update_incremental_cursor(source, raw_items)
            source.last_crawled_at = datetime.now(timezone.utc)
            source.failure_count = 0
            if source.status == "error":
                source.status = "active"
            self.db.add(
                SourceRunLog(
                    source_id=source_id,
                    source_key=source_key,
                    source_name=source_display_name,
                    job_id=job_id,
                    status="success",
                    fetched=len(raw_items),
                    ingested=created_count,
                    updated=updated_count,
                    skipped=sum(skip_reasons.values()),
                )
            )
            await self.db.commit()
            return CollectorRunItem(
                source=source_key,
                source_name=source_display_name,
                fetched=len(raw_items),
                ingested=created_count,
                updated=updated_count,
                skipped=sum(skip_reasons.values()),
                source_discovery_candidates=source_discovery_candidates,
                skip_reasons=skip_reasons,
            )
        except Exception as exc:
            await self.db.rollback()
            result = await self.db.execute(select(TenderSource).where(TenderSource.id == source_id))
            failed_source = result.scalar_one_or_none()
            if failed_source:
                failed_source.failure_count += 1
                if failed_source.failure_count >= 3:
                    failed_source.status = "error"
                source_display_name = failed_source.name
                self.db.add(
                    SourceRunLog(
                        source_id=failed_source.id,
                        source_key=source_key,
                        source_name=source_display_name,
                        job_id=job_id,
                        status="failed",
                        error_message=str(exc),
                    )
                )
            await self.db.commit()
            return CollectorRunItem(
                source=source_key,
                source_name=source_display_name,
                error=str(exc),
            )

    def _should_discover_origin_for_intermediate_source(self, source: TenderSource, source_key: str) -> bool:
        access_config = dict(source.access_config or {})
        connector_key = str(access_config.get("connector_key") or "").strip()
        return source_key in INTERMEDIATE_SOURCE_DISCOVERY_CONNECTORS or connector_key in INTERMEDIATE_SOURCE_DISCOVERY_CONNECTORS

    async def _has_origin_discovery_for_tender(self, source: TenderSource, tender) -> bool:
        title = str(getattr(tender, "title", "") or "").strip()
        if not title:
            return False
        result = await self.db.execute(
            select(DiscoveredSourceCandidate.id)
            .where(DiscoveredSourceCandidate.discovered_from_source_id == source.id)
            .where(DiscoveredSourceCandidate.sample_title == title)
            .limit(1)
        )
        return result.first() is not None

    def _attach_incremental_metadata(self, metadata: Dict[str, str], source: TenderSource) -> None:
        since = self._cursor_datetime(source.last_seen_publish_time)
        if since:
            metadata["last_seen_publish_time"] = since.isoformat()
        if source.last_seen_source_url:
            metadata["last_seen_source_url"] = source.last_seen_source_url

    def _attach_tls_metadata(self, metadata: Dict[str, str], source: TenderSource) -> None:
        access_config = dict(source.access_config or {})
        value = access_config.get("verify_tls", self.settings.collector_verify_tls)
        metadata["verify_tls"] = "true" if parse_bool(value) else "false"

    def _filter_incremental_raw_items(
        self,
        raw_items: List[RawTender],
        source: TenderSource,
    ) -> tuple[List[RawTender], int]:
        since = self._cursor_datetime(source.last_seen_publish_time)
        seen_url = (source.last_seen_source_url or "").strip()
        if not since and not seen_url:
            return raw_items, 0

        output: List[RawTender] = []
        skipped = 0
        for index, item in enumerate(raw_items):
            if seen_url and item.source_url == seen_url:
                skipped += len(raw_items) - index
                break

            publish_time = self._cursor_datetime(item.publish_time)
            if since and publish_time:
                if publish_time < since:
                    skipped += len(raw_items) - index
                    break
                if publish_time == since and not seen_url:
                    skipped += 1
                    continue

            output.append(item)
        return output, skipped

    def _update_incremental_cursor(self, source: TenderSource, raw_items: List[RawTender]) -> None:
        if not raw_items:
            return

        first_url = (raw_items[0].source_url or "").strip()
        if first_url:
            source.last_seen_source_url = first_url

        publish_times = [self._cursor_datetime(item.publish_time) for item in raw_items]
        publish_times = [item for item in publish_times if item is not None]
        if publish_times:
            source.last_seen_publish_time = max(publish_times)

    @staticmethod
    def _cursor_datetime(value: Optional[datetime]) -> Optional[datetime]:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    async def _authorization_payload(self, source: TenderSource) -> Optional[dict]:
        if not source.auth_required and source.access_mode != "authorized_account":
            return {}
        return await SourceAuthorizationService(self.db).active_session_payload(source)

    def _attach_authorization_metadata(self, metadata: Dict[str, str], auth_payload: Optional[dict]) -> None:
        if not auth_payload:
            return
        headers = auth_payload.get("headers")
        cookies = auth_payload.get("cookies") or auth_payload.get("cookie")
        storage_state = auth_payload.get("storage_state")
        if isinstance(headers, dict) and headers:
            metadata["auth_headers"] = json.dumps(headers, ensure_ascii=False)
        if cookies:
            metadata["auth_cookies"] = json.dumps(cookies, ensure_ascii=False)
        if storage_state:
            metadata["auth_storage_state"] = json.dumps(storage_state, ensure_ascii=False)

    async def _record_authorization_blocked(
        self,
        source: TenderSource,
        source_key: str,
        job_id: Optional[str],
    ) -> CollectorRunItem:
        status = source.auth_status or "pending_login"
        if status == "expired":
            error = "授权已过期，请重新登录后同步"
        elif status == "waiting_login":
            error = "等待用户完成授权登录"
        elif status == "revoked":
            error = "授权已撤销，请重新登录后同步"
        else:
            error = "该数据源需要登录授权，请先完成授权登录"
            source.auth_status = "pending_login"
        self.db.add(
            SourceRunLog(
                source_id=source.id,
                source_key=source_key,
                source_name=source.name,
                job_id=job_id,
                status="failed",
                error_message=error,
            )
        )
        await self.db.commit()
        return CollectorRunItem(source=source_key, source_name=source.name, error=error)

    def _connector_for_source(self, source: TenderSource):
        access_config = dict(source.access_config or {})
        connector_key = str(access_config.get("connector_key") or "").strip()
        domain = str(access_config.get("domain") or "").lower()
        base_url = (source.base_url or "").lower()

        if not connector_key and ("crpsz.com" in domain or "szecp.com.cn" in domain or "crpsz.com" in base_url):
            connector_key = "crpsz"

        if connector_key:
            return get_connector(connector_key), connector_key

        if source.access_mode == "public_web":
            list_paths = access_config.get("list_paths") or []
            list_url = str(access_config.get("list_url") or access_config.get("public_api_url") or "").strip()
            crawl_strategy = str(access_config.get("crawl_strategy") or "").strip().lower()
            if isinstance(list_paths, str):
                list_paths = [list_paths]
            if not list_paths and list_url:
                list_paths = [list_url]
            if list_paths and crawl_strategy == "rendered_browser":
                connector = BrowserRenderedTenderConnector(
                    name=f"source:{source.id}",
                    default_source_name=source.name,
                    default_base_url=source.base_url,
                    list_paths=list_paths,
                    region_name=source.region or "\u5168\u56fd",
                    industry_tags=[source.industry or "\u7efc\u5408"],
                )
                return connector, f"source:{source.id}"
            if list_paths:
                connector = GenericHtmlTenderConnector(
                    name=f"source:{source.id}",
                    default_source_name=source.name,
                    default_base_url=source.base_url,
                    list_paths=list_paths,
                    region_name=source.region or "全国",
                    industry_tags=[source.industry or "综合"],
                    referer_path="/",
                )
                return connector, f"source:{source.id}"

        raise ValueError("该数据源已接入，但尚未配置采集规则；请在配置里填写公告列表 URL，或绑定内置采集器")

    async def _ensure_source(self, name: str, source_type: str, base_url: str, source_name: str) -> TenderSource:
        meta = SOURCE_META.get(source_name, {})
        result = await self.db.execute(select(TenderSource).where(TenderSource.name == name))
        source = result.scalar_one_or_none()
        if source:
            if self._refresh_builtin_source(source, source_type, base_url, meta):
                await self.db.commit()
                await self.db.refresh(source)
            return source

        return await TenderSourceRepository(self.db).create(
            TenderSourceCreate(
                name=name,
                source_type=source_type,
                access_mode=str(meta.get("access_mode", "public_web")),
                access_config=dict(meta.get("access_config", {})),
                base_url=base_url,
                region=str(meta.get("region", "全国")),
                industry=str(meta.get("industry", "综合")),
                priority=1,
                status="active",
                auth_required=bool(meta.get("auth_required", False)),
                auth_basis=str(meta.get("auth_basis", "公开页面")),
                owner="数据运营",
                compliance_status="confirmed",
                crawl_interval_minutes=int(meta.get("crawl_interval_minutes", 120)),
                notes=str(meta.get("notes", "主动同步自动创建")),
            )
        )

    def _refresh_builtin_source(
        self,
        source: TenderSource,
        source_type: str,
        base_url: str,
        meta: Dict[str, object],
    ) -> bool:
        if not meta:
            return False
        changed = False
        desired = {
            "source_type": source_type,
            "access_mode": str(meta.get("access_mode", "public_web")),
            "base_url": base_url,
            "region": str(meta.get("region", source.region or "全国")),
            "industry": str(meta.get("industry", source.industry or "综合")),
            "auth_required": bool(meta.get("auth_required", False)),
            "auth_basis": str(meta.get("auth_basis", source.auth_basis or "公开页面")),
            "compliance_status": "confirmed",
            "crawl_interval_minutes": int(meta.get("crawl_interval_minutes", source.crawl_interval_minutes or 120)),
            "notes": str(meta.get("notes", source.notes or "主动同步自动创建")),
        }
        for key, value in desired.items():
            if getattr(source, key) != value:
                setattr(source, key, value)
                changed = True

        if not source.auth_required and source.access_mode != "authorized_account" and source.auth_status != "not_required":
            source.auth_status = "not_required"
            changed = True

        if source.status == "error":
            source.status = "active"
            source.failure_count = 0
            changed = True

        expected_config = dict(meta.get("access_config", {}))
        if expected_config:
            access_config = dict(source.access_config or {})
            for key, value in expected_config.items():
                if access_config.get(key) != value:
                    access_config[key] = value
                    changed = True
            if changed:
                source.access_config = access_config
        return changed
