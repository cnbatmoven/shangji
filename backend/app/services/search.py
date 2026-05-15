import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple

from opensearchpy import OpenSearch
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.tender import Tender
from app.repositories.tender_repository import TenderRepository
from app.services.business_category import BUSINESS_CATEGORIES


logger = logging.getLogger("app.search")

INDEX_MAPPING = {
    "settings": {"number_of_shards": 1, "number_of_replicas": 0},
    "mappings": {
        "properties": {
            "id": {"type": "keyword"},
            "source_id": {"type": "keyword"},
            "source_name": {"type": "keyword"},
            "source_url": {"type": "keyword"},
            "title": {"type": "text", "fields": {"keyword": {"type": "keyword"}}},
            "announcement_type": {"type": "keyword"},
            "procurement_method": {"type": "keyword"},
            "buyer_name": {"type": "text", "fields": {"keyword": {"type": "keyword"}}},
            "agency_name": {"type": "text", "fields": {"keyword": {"type": "keyword"}}},
            "region_name": {"type": "keyword"},
            "business_category": {"type": "keyword"},
            "category_confidence": {"type": "float"},
            "category_source": {"type": "keyword"},
            "category_model": {"type": "keyword"},
            "category_reason": {"type": "text"},
            "industry_tags": {"type": "keyword"},
            "keywords": {"type": "keyword"},
            "publish_time": {"type": "date"},
            "bid_deadline": {"type": "date"},
            "status": {"type": "keyword"},
            "normalized_text": {"type": "text"},
        }
    },
}

CATEGORY_MAPPING_UPDATE = {
    "business_category": {"type": "keyword"},
    "category_confidence": {"type": "float"},
    "category_source": {"type": "keyword"},
    "category_model": {"type": "keyword"},
    "category_reason": {"type": "text"},
}

EXPIRED_DEADLINE_GRACE_DAYS = 7
NO_DEADLINE_LOOKBACK_DAYS = 60
VALID_SEARCH_SCOPES = {"useful", "all", "raw"}
SOURCE_REVIEW_SCOPES = {"useful", "all"}

TERMINAL_NOTICE_WORDS = (
    "中标",
    "成交",
    "结果",
    "候选人",
    "废标",
    "终止",
    "流标",
    "失败",
    "更正",
    "变更",
    "澄清",
    "答疑",
)

OPPORTUNITY_WORDS = (
    "招标",
    "采购",
    "磋商",
    "谈判",
    "询价",
    "比选",
    "比价",
    "竞价",
    "遴选",
    "征集",
    "招募",
    "供应商",
    "框架协议",
    "采购意向",
    "商机需求",
)

IRRELEVANT_NOTICE_WORDS = (
    "国有建设用地",
    "建设用地使用权",
    "土地使用权",
    "土地出让",
    "用地使用权出让",
    "挂牌出让",
    "拍卖出让",
    "采矿权",
    "探矿权",
    "矿业权",
    "国有产权",
    "产权交易",
    "资产转让",
    "股权转让",
    "债权转让",
    "房屋租赁权",
    "商铺租赁权",
    "场地租赁权",
    "摊位租赁权",
    "租赁权拍卖",
    "房屋招租",
    "场地招租",
    "商铺招租",
    "拍卖公告",
)


@dataclass
class TenderSearchResult:
    items: List[Tender]
    total: int
    highlights: Dict[str, Dict[str, List[str]]] = field(default_factory=dict)
    aggregations: Dict[str, List[Dict[str, Any]]] = field(default_factory=dict)


@lru_cache
def get_search_client() -> OpenSearch:
    settings = get_settings()
    options: Dict[str, Any] = {
        "hosts": [settings.opensearch_url],
        "timeout": 10,
        "verify_certs": settings.opensearch_verify_certs,
    }
    if not settings.opensearch_verify_certs:
        options["ssl_show_warn"] = False
    if settings.opensearch_username and settings.opensearch_password:
        options["http_auth"] = (settings.opensearch_username, settings.opensearch_password)
    return OpenSearch(**options)


def index_name() -> str:
    return get_settings().opensearch_tenders_index


def build_search_document(tender: Tender) -> Dict[str, Any]:
    return {
        "id": tender.id,
        "source_id": tender.source_id,
        "title": tender.title,
        "announcement_type": tender.announcement_type,
        "procurement_method": tender.procurement_method,
        "buyer_name": tender.buyer_name,
        "agency_name": tender.agency_name,
        "region_name": tender.region_name,
        "business_category": tender.business_category,
        "category_confidence": tender.category_confidence,
        "category_source": tender.category_source,
        "category_model": tender.category_model,
        "category_reason": tender.category_reason,
        "industry_tags": tender.industry_tags,
        "keywords": tender.keywords,
        "publish_time": tender.publish_time.isoformat() if tender.publish_time else None,
        "bid_deadline": tender.bid_deadline.isoformat() if tender.bid_deadline else None,
        "status": tender.status,
        "normalized_text": tender.normalized_text,
        "source_name": tender.source_name,
        "source_url": tender.source_url,
    }


async def index_tender(tender: Tender) -> None:
    try:
        await asyncio.to_thread(_index_tender_sync, tender)
    except Exception as exc:
        # Search indexing must not block ingestion. A reindex script can repair gaps.
        logger.warning("opensearch index failed tender_id=%s error=%s", getattr(tender, "id", ""), exc)
        return


async def reindex_tenders(db: AsyncSession, batch_size: int = 100) -> Dict[str, int]:
    indexed = 0
    result = await db.stream_scalars(select(Tender).order_by(Tender.created_at.asc()))
    async for tender in result:
        await index_tender(tender)
        indexed += 1
        if indexed % batch_size == 0:
            await asyncio.sleep(0)
    return {"indexed": indexed}


async def search_tenders(
    db: AsyncSession,
    q: Optional[str] = None,
    region_name: Optional[str] = None,
    announcement_type: Optional[str] = None,
    source_type: Optional[str] = None,
    brand: Optional[str] = None,
    category: Optional[str] = None,
    created_from: Optional[datetime] = None,
    created_to: Optional[datetime] = None,
    scope: str = "useful",
    favorite_only: bool = False,
    page: int = 1,
    page_size: int = 20,
) -> TenderSearchResult:
    if scope not in VALID_SEARCH_SCOPES:
        scope = "useful"
    include_all = scope in {"all", "raw"}
    requires_confirmed_source_url = scope in SOURCE_REVIEW_SCOPES
    if source_type or include_all or favorite_only or created_from or created_to or requires_confirmed_source_url:
        repository = TenderRepository(db)
        items, total = await repository.list(
            q=q,
            region_name=region_name,
            announcement_type=announcement_type,
            source_type=source_type,
            brand=brand,
            category=category,
            created_from=created_from,
            created_to=created_to,
            scope=scope,
            favorite_only=favorite_only,
            page=page,
            page_size=page_size,
        )
        aggregations = await repository.aggregations(
            q=q,
            region_name=region_name,
            announcement_type=announcement_type,
            source_type=source_type,
            brand=brand,
            category=category,
            created_from=created_from,
            created_to=created_to,
            scope=scope,
            favorite_only=favorite_only,
        )
        return TenderSearchResult(items=items, total=total, aggregations=aggregations)

    try:
        ids, total, highlights, aggregations = await asyncio.to_thread(
            _search_sync,
            q=q,
            region_name=region_name,
            announcement_type=announcement_type,
            brand=brand,
            category=category,
            include_all=include_all,
            page=page,
            page_size=page_size,
        )
    except Exception as exc:
        logger.warning("opensearch search failed; falling back to database query error=%s", exc)
        repository = TenderRepository(db)
        items, total = await repository.list(
            q=q,
            region_name=region_name,
            announcement_type=announcement_type,
            source_type=source_type,
            brand=brand,
            category=category,
            created_from=created_from,
            created_to=created_to,
            scope=scope,
            page=page,
            page_size=page_size,
        )
        aggregations = await repository.aggregations(
            q=q,
            region_name=region_name,
            announcement_type=announcement_type,
            source_type=source_type,
            brand=brand,
            category=category,
            created_from=created_from,
            created_to=created_to,
            scope=scope,
        )
        return TenderSearchResult(items=items, total=total, aggregations=aggregations)

    if not ids:
        return TenderSearchResult(items=[], total=total, aggregations=aggregations)
    result = await db.execute(select(Tender).where(Tender.id.in_(ids)))
    rows = list(result.scalars().all())
    row_map = {item.id: item for item in rows}
    return TenderSearchResult(
        items=[row_map[item_id] for item_id in ids if item_id in row_map],
        total=total,
        highlights=highlights,
        aggregations=aggregations,
    )


def ensure_index() -> None:
    client = get_search_client()
    name = index_name()
    if not client.indices.exists(index=name):
        client.indices.create(index=name, body=INDEX_MAPPING)
    else:
        try:
            client.indices.put_mapping(index=name, body={"properties": CATEGORY_MAPPING_UPDATE})
        except Exception as exc:
            logger.warning("opensearch mapping update failed index=%s error=%s", name, exc)
            return


def _index_tender_sync(tender: Tender) -> None:
    ensure_index()
    get_search_client().index(index=index_name(), id=tender.id, body=build_search_document(tender), refresh=False)


def search_health() -> Dict[str, Any]:
    name = index_name()
    try:
        client = get_search_client()
        exists = bool(client.indices.exists(index=name))
        if not exists:
            return {"status": "degraded", "index": name, "exists": False, "reason": "index_missing"}
        health = client.cluster.health(index=name)
        return {
            "status": "ok",
            "index": name,
            "exists": True,
            "cluster_status": health.get("status"),
            "number_of_nodes": health.get("number_of_nodes"),
            "active_shards": health.get("active_shards"),
        }
    except Exception as exc:
        return {"status": "degraded", "index": name, "exists": None, "error": str(exc)[:300]}


def _search_sync(
    q: Optional[str],
    region_name: Optional[str],
    announcement_type: Optional[str],
    brand: Optional[str],
    category: Optional[str],
    include_all: bool,
    page: int,
    page_size: int,
) -> Tuple[List[str], int, Dict[str, Dict[str, List[str]]], Dict[str, List[Dict[str, Any]]]]:
    ensure_index()
    must = []
    filters = []
    for value in [q, brand]:
        if value:
            must.append(
                {
                    "multi_match": {
                        "query": value,
                        "fields": ["title^3", "buyer_name^2", "agency_name", "normalized_text", "keywords", "industry_tags"],
                        "type": "best_fields",
                    }
                }
            )
    if category:
        if category in BUSINESS_CATEGORIES:
            filters.append({"term": {"business_category": category}})
        else:
            must.append(
                {
                    "multi_match": {
                        "query": category,
                        "fields": [
                            "business_category^4",
                            "title^3",
                            "buyer_name^2",
                            "agency_name",
                            "normalized_text",
                            "keywords",
                            "industry_tags",
                        ],
                        "type": "best_fields",
                    }
                }
            )
    if region_name:
        filters.append({"term": {"region_name": region_name}})
    if announcement_type:
        filters.append({"term": {"announcement_type": announcement_type}})
    if not include_all:
        filters.extend(_quality_filters())

    body = {
        "query": {"bool": {"must": must or [{"match_all": {}}], "filter": filters}},
        "from": max(page - 1, 0) * page_size,
        "size": page_size,
        "sort": [{"publish_time": {"order": "desc", "missing": "_last"}}, {"_score": {"order": "desc"}}],
        "highlight": {
            "pre_tags": ["[[hl]]"],
            "post_tags": ["[[/hl]]"],
            "fields": {
                "title": {"number_of_fragments": 0},
                "buyer_name": {"number_of_fragments": 0},
                "agency_name": {"number_of_fragments": 0},
                "normalized_text": {"fragment_size": 140, "number_of_fragments": 1},
            },
        },
        "aggs": {
            "region_name": {"terms": {"field": "region_name", "size": 20}},
            "announcement_type": {"terms": {"field": "announcement_type", "size": 20}},
            "source_name": {"terms": {"field": "source_name", "size": 20}},
            "business_category": {"terms": {"field": "business_category", "size": 20}},
            "industry_tags": {"terms": {"field": "industry_tags", "size": 20}},
            "keywords": {"terms": {"field": "keywords", "size": 20}},
        },
    }
    response = get_search_client().search(index=index_name(), body=body)
    hits = response.get("hits", {})
    total_raw = hits.get("total", 0)
    total = int(total_raw.get("value", 0) if isinstance(total_raw, dict) else total_raw)
    hit_items = hits.get("hits", [])
    highlights = {item["_id"]: item.get("highlight", {}) for item in hit_items if item.get("highlight")}
    aggregations = _parse_aggregations(response.get("aggregations", {}))
    return [item["_id"] for item in hit_items], total, highlights, aggregations


def _quality_filters() -> List[Dict[str, Any]]:
    fields = ["title", "announcement_type", "procurement_method", "buyer_name", "agency_name", "normalized_text"]
    deadline_cutoff = (datetime.now(timezone.utc) - timedelta(days=EXPIRED_DEADLINE_GRACE_DAYS)).isoformat()
    publish_cutoff = (datetime.now(timezone.utc) - timedelta(days=NO_DEADLINE_LOOKBACK_DAYS)).isoformat()
    return [
        {
            "bool": {
                "must_not": [
                    {"multi_match": {"query": word, "fields": fields, "operator": "and"}}
                    for word in (*IRRELEVANT_NOTICE_WORDS, *TERMINAL_NOTICE_WORDS)
                ]
            }
        },
        {
            "bool": {
                "should": [
                    {"multi_match": {"query": word, "fields": fields, "operator": "and"}}
                    for word in OPPORTUNITY_WORDS
                ],
                "minimum_should_match": 1,
            }
        },
        {
            "bool": {
                "should": [
                    {"range": {"bid_deadline": {"gte": deadline_cutoff}}},
                    {
                        "bool": {
                            "must_not": [{"exists": {"field": "bid_deadline"}}],
                            "should": [
                                {"range": {"publish_time": {"gte": publish_cutoff}}},
                                {"bool": {"must_not": [{"exists": {"field": "publish_time"}}]}},
                            ],
                            "minimum_should_match": 1,
                        }
                    },
                ],
                "minimum_should_match": 1,
            }
        },
    ]


def _parse_aggregations(raw: Dict[str, Any]) -> Dict[str, List[Dict[str, Any]]]:
    parsed: Dict[str, List[Dict[str, Any]]] = {}
    for name, value in raw.items():
        buckets = []
        for bucket in value.get("buckets", []):
            key = str(bucket.get("key", "")).strip()
            if key:
                buckets.append({"key": key, "count": int(bucket.get("doc_count", 0))})
        parsed[name] = buckets
    return parsed
