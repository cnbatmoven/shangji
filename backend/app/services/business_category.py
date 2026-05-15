import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import httpx

from app.core.config import get_settings
from app.services.dedup import normalize_text


BUSINESS_CATEGORIES: Tuple[str, ...] = (
    "品牌营销",
    "广告媒介",
    "内容视频",
    "活动赛事",
    "工程建设",
    "设计制作",
    "信息化数据",
    "土地资产",
    "运营服务",
    "结果变更",
    "其他机会",
)

DEFAULT_BUSINESS_CATEGORY = "其他机会"


@dataclass(frozen=True)
class CategoryPrediction:
    category: str
    confidence: float
    reason: str
    source: str
    model: Optional[str] = None
    classified_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass(frozen=True)
class CategoryRule:
    category: str
    strong_terms: Tuple[str, ...]
    weak_terms: Tuple[str, ...] = ()
    negative_terms: Tuple[str, ...] = ()
    reason: str = ""


FOLLOWUP_TERMS = (
    "中标",
    "成交",
    "结果",
    "入围",
    "候选人",
    "变更",
    "更正",
    "澄清",
    "答疑",
    "废标",
    "流标",
    "终止",
    "失败",
    "二次公告",
)

LAND_ASSET_TERMS = (
    "国有建设用地",
    "建设用地使用权",
    "土地使用权",
    "土地出让",
    "挂牌出让",
    "拍卖出让",
    "采矿权",
    "探矿权",
    "矿业权",
    "产权交易",
    "资产转让",
    "股权转让",
    "债权转让",
    "租赁权",
    "房屋招租",
    "商铺招租",
    "场地招租",
    "摊位招租",
)

ENGINEERING_TERMS = (
    "工程",
    "施工",
    "EPC",
    "总承包",
    "监理",
    "勘察",
    "施工图",
    "初步设计",
    "改造",
    "管网",
    "供热管道",
    "土地平整",
    "配套设施",
    "城市更新",
    "道路",
    "桥梁",
    "房建",
    "装修",
    "修缮",
)

RULES: Tuple[CategoryRule, ...] = (
    CategoryRule(
        category="品牌营销",
        strong_terms=("品牌", "营销", "宣传", "公关", "传播", "推广", "策划", "整合营销"),
        weak_terms=("形象", "推广服务", "品牌服务", "宣传服务"),
        negative_terms=("中标", "成交", "结果", "入围", "工程", "施工", "土地", "设备", "器材", "手术床", "病床", "货物采购"),
        reason="命中品牌、营销、传播或宣传推广类词",
    ),
    CategoryRule(
        category="广告媒介",
        strong_terms=("广告", "媒介", "媒体", "投放", "户外", "广告牌", "广告制作", "广告服务"),
        weak_terms=("刊登", "版面", "灯箱", "屏幕资源"),
        reason="命中广告媒介或投放资源类词",
    ),
    CategoryRule(
        category="内容视频",
        strong_terms=("视频", "短视频", "直播", "达人", "小红书", "抖音", "内容制作", "拍摄", "摄制", "宣传片"),
        weak_terms=("剪辑", "摄影", "摄像", "内容生产", "赛事制作", "节目制作"),
        reason="命中视频、直播、达人或内容制作类词",
    ),
    CategoryRule(
        category="活动赛事",
        strong_terms=("活动", "会务", "会议", "展会", "大赛", "赛事", "庆典", "论坛", "招商会"),
        weak_terms=("执行服务", "布展", "展览", "活动服务"),
        negative_terms=("运维服务平台", "信息平台", "疾病预防", "疫情防控", "赛事制作", "视频制作"),
        reason="命中活动、会务、展会或赛事执行类词",
    ),
    CategoryRule(
        category="工程建设",
        strong_terms=ENGINEERING_TERMS,
        weak_terms=("建设项目", "安装", "改建", "扩建", "维护工程", "住宅项目", "产业园"),
        negative_terms=("广告制作", "视频制作", "内容制作"),
        reason="命中工程、施工、EPC、监理、勘察或管网改造类词",
    ),
    CategoryRule(
        category="设计制作",
        strong_terms=("设计", "印刷", "标识", "标牌", "物料", "制作", "包装", "展陈", "导视"),
        weak_terms=("画册", "海报", "门头", "视觉", "VI", "展板"),
        negative_terms=ENGINEERING_TERMS + ("工程设计", "施工图设计", "勘察设计", "初步设计", "EPC", "总承包", "土地平整", "国土变更调查"),
        reason="命中视觉设计、印刷、物料制作或标识标牌类词",
    ),
    CategoryRule(
        category="信息化数据",
        strong_terms=("信息化", "系统", "平台", "数据", "软件", "运维", "智慧", "数字化", "网络", "安全", "云", "服务器"),
        weak_terms=("接口", "数据库", "管理平台", "综合管理", "信息系统", "智能化"),
        negative_terms=LAND_ASSET_TERMS + ("工程施工", "施工总承包"),
        reason="命中系统、平台、数据、软件或数字化运维类词",
    ),
    CategoryRule(
        category="土地资产",
        strong_terms=LAND_ASSET_TERMS,
        weak_terms=("拍卖公告", "租赁公告", "产权项目", "资产处置"),
        reason="命中土地出让、产权资产、租赁权或拍卖类词",
    ),
    CategoryRule(
        category="运营服务",
        strong_terms=("物业", "保安", "设备", "器材", "家具", "食材", "保洁", "运营", "维护", "手术床", "病床", "仪器", "耗材"),
        weak_terms=("货物采购", "管理服务", "综合服务", "后勤", "租车", "检测", "咨询服务"),
        negative_terms=("系统平台", "信息化平台", "工程", "施工", "广告", "视频"),
        reason="命中物业、设备、耗材、后勤或综合运营服务类词",
    ),
    CategoryRule(
        category="结果变更",
        strong_terms=FOLLOWUP_TERMS,
        reason="命中中标、结果、变更、澄清或终止等后续公告词",
    ),
)


def category_display_options() -> List[str]:
    return list(BUSINESS_CATEGORIES)


async def classify_tender_business_category(item: Any, normalized_text: Optional[str] = None) -> CategoryPrediction:
    settings = get_settings()
    rule_prediction = classify_by_rules(item, normalized_text=normalized_text)
    if rule_prediction.confidence >= settings.llm_rule_confidence_threshold:
        return rule_prediction

    if settings.llm_classification_enabled and (settings.llm_api_key or settings.openai_api_key):
        llm_prediction = await classify_with_llm(item, normalized_text=normalized_text)
        if llm_prediction:
            return llm_prediction

    return rule_prediction


def classify_by_rules(item: Any, normalized_text: Optional[str] = None) -> CategoryPrediction:
    parts = _build_text_parts(item, normalized_text)
    priority_text = f"{parts['title']} {parts['tags']}"
    full_text = f"{priority_text} {parts['source']} {parts['body']}"
    title_source_text = f"{priority_text} {parts['source']}"

    if _contains_any(priority_text, FOLLOWUP_TERMS):
        return _prediction("结果变更", 0.96, "标题或公告类型命中中标、结果、变更等后续公告词", "rule")
    if _contains_any(title_source_text, LAND_ASSET_TERMS):
        return _prediction("土地资产", 0.95, "公告内容命中土地出让、产权资产或租赁权词", "rule")

    scored = sorted(
        (_score_rule(rule, parts) for rule in RULES if rule.category not in {"结果变更", "土地资产"}),
        key=lambda item: item[1],
        reverse=True,
    )
    top_rule, top_score = scored[0]
    second_score = scored[1][1] if len(scored) > 1 else 0
    margin = top_score - second_score

    if top_score >= 5 and margin >= 2:
        confidence = min(0.94, 0.64 + top_score * 0.035 + margin * 0.025)
        return _prediction(top_rule.category, confidence, top_rule.reason, "rule")
    if top_score >= 3:
        confidence = min(0.74, 0.50 + top_score * 0.035 + max(margin, 0) * 0.02)
        reason = f"规则倾向{top_rule.category}，但命中不够集中，适合LLM复核"
        return _prediction(top_rule.category, confidence, reason, "rule")

    return _prediction(DEFAULT_BUSINESS_CATEGORY, 0.40, "未命中稳定业务品类规则", "fallback")


async def classify_with_llm(item: Any, normalized_text: Optional[str] = None) -> Optional[CategoryPrediction]:
    settings = get_settings()
    api_key = settings.llm_api_key or settings.openai_api_key
    if not api_key:
        return None

    payload = {
        "model": settings.llm_model,
        "temperature": 0,
        "messages": [
            {
                "role": "system",
                "content": (
                    "你是招投标公告业务分类器。只根据公告真实业务对象分类，不要被采购方式、来源平台干扰。"
                    "必须只输出JSON，格式为：{\"category\":\"...\",\"confidence\":0.0,\"reason\":\"...\"}。"
                    f"category只能从这些值中选择：{', '.join(BUSINESS_CATEGORIES)}。"
                    "中标、成交、结果、变更、澄清、废标、终止等后续公告优先归为“结果变更”。"
                    "工程设计、施工图设计、监理、勘察、EPC归为“工程建设”，不要归为“设计制作”。"
                    "理由控制在80个中文以内。"
                ),
            },
            {"role": "user", "content": _build_llm_user_prompt(item, normalized_text)},
        ],
    }
    url = f"{settings.llm_base_url.rstrip('/')}/chat/completions"
    if "deepseek" not in settings.llm_base_url.lower():
        payload["response_format"] = {"type": "json_object"}
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    try:
        async with httpx.AsyncClient(
            timeout=settings.llm_classification_timeout_seconds,
            trust_env=settings.llm_http_trust_env,
        ) as client:
            response = await client.post(url, headers=headers, json=payload)
            response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code in {400, 422} and "response_format" in payload:
            payload.pop("response_format", None)
            try:
                async with httpx.AsyncClient(
                    timeout=settings.llm_classification_timeout_seconds,
                    trust_env=settings.llm_http_trust_env,
                ) as client:
                    response = await client.post(url, headers=headers, json=payload)
                    response.raise_for_status()
            except httpx.HTTPError:
                return None
        else:
            return None
    except httpx.HTTPError:
        return None

    content = _extract_llm_content(response.json())
    parsed = _parse_json_object(content)
    if not parsed:
        return None

    category = _normalize_category(parsed.get("category"))
    if not category:
        return None
    confidence = _coerce_confidence(parsed.get("confidence"))
    if confidence < settings.llm_min_confidence:
        confidence = max(confidence, 0.55)
    reason = normalize_text(str(parsed.get("reason") or "LLM根据标题、类型和正文摘要判断"))[:240]
    return _prediction(category, confidence, reason, "llm", model=settings.llm_model)


def _score_rule(rule: CategoryRule, parts: Dict[str, str]) -> Tuple[CategoryRule, int]:
    title = parts["title"]
    tags = parts["tags"]
    source = parts["source"]
    body = parts["body"]
    priority_text = f"{title} {tags}"
    full_text = f"{priority_text} {source} {body}"

    if rule.negative_terms and _contains_any(priority_text, rule.negative_terms):
        return rule, 0

    score = 0
    score += 3 * _count_matches(title, rule.strong_terms)
    score += 2 * _count_matches(tags, rule.strong_terms)
    score += _count_matches(source, rule.strong_terms)
    score += _count_matches(body, rule.strong_terms)
    score += 2 * _count_matches(priority_text, rule.weak_terms)
    score += _count_matches(full_text, rule.weak_terms)

    if rule.category == "工程建设" and _contains_any(priority_text, ("工程设计", "施工图设计", "勘察设计", "EPC")):
        score += 4
    if rule.category == "内容视频" and _contains_any(priority_text, ("内容制作", "视频制作", "短视频", "直播")):
        score += 4
    if rule.category == "设计制作" and _contains_any(priority_text, ("工程设计", "施工图设计", "勘察设计", "初步设计")):
        score = 0
    if rule.category == "设计制作" and _contains_any(title, ("设计", "印刷", "标识", "标牌", "物料", "制作")):
        score += 4
    if rule.category == "品牌营销" and _contains_any(priority_text, ("中标", "成交", "结果", "手术床", "病床", "设备", "器材")):
        score = 0

    return rule, score


def _build_text_parts(item: Any, normalized_text: Optional[str] = None) -> Dict[str, str]:
    body = normalized_text or _value(item, "normalized_text") or _value(item, "raw_content") or ""
    tags = " ".join(_as_list(_value(item, "industry_tags")) + _as_list(_value(item, "keywords")))
    title = _normalize_title_for_category(_value(item, "title") or "")
    return {
        "title": _clean_join(title, _value(item, "announcement_type"), _value(item, "procurement_method")),
        "source": _clean_join(_value(item, "buyer_name"), _value(item, "agency_name"), _value(item, "region_name")),
        "tags": normalize_text(tags),
        "body": normalize_text(str(body))[:1600],
    }


def _build_llm_user_prompt(item: Any, normalized_text: Optional[str]) -> str:
    fields = [
        ("标题", _value(item, "title")),
        ("公告类型", _value(item, "announcement_type")),
        ("采购方式", _value(item, "procurement_method")),
        ("采购人", _value(item, "buyer_name")),
        ("代理机构", _value(item, "agency_name")),
        ("地区", _value(item, "region_name")),
        ("行业标签", "、".join(_as_list(_value(item, "industry_tags")))),
        ("关键词", "、".join(_as_list(_value(item, "keywords")))),
        ("正文摘要", normalize_text(normalized_text or _value(item, "normalized_text") or _value(item, "raw_content") or "")[:1200]),
    ]
    return "\n".join(f"{label}: {value or '-'}" for label, value in fields)


def _prediction(
    category: str,
    confidence: float,
    reason: str,
    source: str,
    model: Optional[str] = None,
) -> CategoryPrediction:
    return CategoryPrediction(
        category=category,
        confidence=max(0.0, min(1.0, round(float(confidence), 2))),
        reason=normalize_text(reason)[:240],
        source=source,
        model=model,
        classified_at=datetime.now(timezone.utc),
    )


def _value(item: Any, name: str) -> Any:
    if isinstance(item, dict):
        return item.get(name)
    return getattr(item, name, None)


def _as_list(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item) for item in value if item]
    if isinstance(value, tuple):
        return [str(item) for item in value if item]
    return [str(value)]


def _clean_join(*values: Any) -> str:
    return normalize_text(" ".join(str(value) for value in values if value))


def _normalize_title_for_category(title: str) -> str:
    cleaned = normalize_text(str(title))
    for marker in ("关于", "采购项目：", "采购项目:"):
        index = cleaned.find(marker)
        if 0 < index < 40 and len(cleaned[index + len(marker) :].strip()) >= 6:
            return cleaned[index + len(marker) :].strip()
    return cleaned


def _contains_any(text: str, terms: Iterable[str]) -> bool:
    normalized = text.lower()
    return any(term.lower() in normalized for term in terms if term)


def _count_matches(text: str, terms: Sequence[str]) -> int:
    normalized = text.lower()
    return sum(1 for term in terms if term and term.lower() in normalized)


def _normalize_category(value: Any) -> Optional[str]:
    if not value:
        return None
    category = normalize_text(str(value))
    if category in BUSINESS_CATEGORIES:
        return category
    aliases = {
        "品牌": "品牌营销",
        "营销": "品牌营销",
        "广告": "广告媒介",
        "媒介": "广告媒介",
        "内容": "内容视频",
        "视频": "内容视频",
        "活动": "活动赛事",
        "赛事": "活动赛事",
        "工程": "工程建设",
        "施工": "工程建设",
        "设计": "设计制作",
        "信息化": "信息化数据",
        "数据": "信息化数据",
        "土地": "土地资产",
        "资产": "土地资产",
        "运营": "运营服务",
        "服务": "运营服务",
        "结果": "结果变更",
        "变更": "结果变更",
        "其他": DEFAULT_BUSINESS_CATEGORY,
    }
    for key, target in aliases.items():
        if key in category:
            return target
    return None


def _coerce_confidence(value: Any) -> float:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return 0.70
    if numeric > 1:
        numeric = numeric / 100
    return max(0.0, min(1.0, round(numeric, 2)))


def _extract_llm_content(response: Dict[str, Any]) -> str:
    choices = response.get("choices") or []
    if not choices:
        return ""
    message = choices[0].get("message") or {}
    content = message.get("content") or ""
    if isinstance(content, list):
        return "".join(str(part.get("text", "")) if isinstance(part, dict) else str(part) for part in content)
    return str(content)


def _parse_json_object(content: str) -> Optional[Dict[str, Any]]:
    if not content:
        return None
    cleaned = content.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.S)
    if fenced:
        cleaned = fenced.group(1)
    if not cleaned.startswith("{"):
        match = re.search(r"\{.*\}", cleaned, flags=re.S)
        cleaned = match.group(0) if match else cleaned
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None
