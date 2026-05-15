from types import SimpleNamespace

from app.services.business_category import classify_by_rules


def notice(**overrides):
    payload = {
        "title": "山东移动2026年滨州分公司邹平市人民医院智能导航系统采购项目_询比公告",
        "announcement_type": "采购公告",
        "procurement_method": "询比",
        "buyer_name": "山东移动",
        "agency_name": "",
        "region_name": "山东",
        "industry_tags": [],
        "keywords": [],
        "normalized_text": "",
    }
    payload.update(overrides)
    return SimpleNamespace(**payload)


def test_followup_notice_is_result_change() -> None:
    prediction = classify_by_rules(
        notice(title="江苏省人民医院关于手术床采购的中标公告", announcement_type="中标公告")
    )

    assert prediction.category == "结果变更"
    assert prediction.confidence >= 0.9
    assert prediction.source == "rule"


def test_engineering_design_is_engineering_not_design_production() -> None:
    prediction = classify_by_rules(notice(title="潮州现代食品产业园椰子水项目土地平整及周边配套设施工程--工程设计"))

    assert prediction.category == "工程建设"
    assert prediction.confidence >= 0.78


def test_land_asset_notice_is_land_asset() -> None:
    prediction = classify_by_rules(notice(title="上海市国有建设用地使用权出让公告(沪告字[2026]第035号)"))

    assert prediction.category == "土地资产"
    assert prediction.confidence >= 0.9


def test_ambiguous_notice_falls_back_without_llm() -> None:
    prediction = classify_by_rules(notice(title="永丰镇荔枝村典型村建设项目", announcement_type="采购公告"))

    assert prediction.category in {"工程建设", "其他机会"}
    assert prediction.confidence < 0.78
