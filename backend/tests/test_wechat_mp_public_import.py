from types import SimpleNamespace

import pytest

from app.core.config import get_settings
from app.schemas.wechat_mp import (
    WechatMpOriginalNoticeCandidateRead,
    WechatMpPublicImportItem,
    WechatMpPublicImportRequest,
    WechatMpPublicImportResponse,
    WechatMpPublicSourceSyncRequest,
)
from app.services.source_discovery_service import (
    SourceCandidateDraft,
    SourceDiscoveryService,
    WebSearchResult,
    build_llm_source_discovery_prompt,
    build_source_search_queries,
    candidate_from_url,
    candidate_drafts_from_article,
    candidate_drafts_from_llm_payload,
    candidate_has_llm_evidence,
    parse_llm_source_discovery_payload,
    search_result_relevant_to_article,
    should_try_llm_source_discovery,
    source_access_config_for_candidate,
    source_discovery_article_from_tender,
    source_url_looks_like_notice_detail,
)
from app.services.source_url_validator import candidate_urls_for_domain
from app.services.wechat_mp_public_import import (
    LinkCandidate,
    WechatMpPublicImportService,
    apply_wechat_link_quality,
    build_source_lookup_url,
    build_tender_payload,
    crpsz_candidate_from_record,
    crpsz_search_payload,
    enrich_original_notice_links,
    first_original_notice_url,
    llm_original_notice_queries_from_payload,
    llm_original_notice_candidates_from_payload,
    original_notice_final_url,
    original_notice_candidate_from_search_result,
    parse_wechat_article,
    validate_original_notice_link_candidates,
    wuliangye_candidate_from_record,
    wuliangye_notice_search_terms,
    wuliangye_search_payload,
)


class _ScalarsResult:
    def __init__(self, items):
        self._items = items

    def scalars(self):
        return self

    def all(self):
        return self._items


class _ScalarResult:
    def __init__(self, value):
        self._value = value

    def scalar_one(self):
        return self._value


@pytest.mark.asyncio
async def test_wechat_public_link_list_uses_server_side_page_window() -> None:
    class FakeDb:
        def __init__(self):
            self.calls = 0
            self.list_stmt = None

        async def execute(self, stmt):
            self.calls += 1
            if self.calls == 1:
                self.list_stmt = stmt
                return _ScalarsResult([])
            return _ScalarResult(241)

    db = FakeDb()
    result = await WechatMpPublicImportService().list_links(db, status="failed", page=3, page_size=50)
    compiled = str(db.list_stmt.compile(compile_kwargs={"literal_binds": True}))

    assert result.total == 241
    assert result.page == 3
    assert result.page_size == 50
    assert "LIMIT 50" in compiled
    assert "OFFSET 100" in compiled


@pytest.mark.asyncio
async def test_discovered_source_candidate_list_uses_server_side_page_window() -> None:
    class FakeDb:
        def __init__(self):
            self.calls = 0
            self.list_stmt = None
            self.committed = False

        async def execute(self, stmt):
            self.calls += 1
            if self.calls == 1:
                self.list_stmt = stmt
                return _ScalarsResult([])
            return _ScalarResult(121)

        async def commit(self):
            self.committed = True

    db = FakeDb()
    result = await SourceDiscoveryService().list_candidates(db, status="pending_review", page=2, page_size=20)
    compiled = str(db.list_stmt.compile(compile_kwargs={"literal_binds": True}))

    assert result.total == 121
    assert result.page == 2
    assert result.page_size == 20
    assert db.committed is False
    assert "LIMIT 20" in compiled
    assert "OFFSET 20" in compiled


def test_parse_wechat_article_extracts_original_links_and_attachments() -> None:
    html = """
    <html>
      <head>
        <meta property="og:title" content="某项目采购公告 - 微信公众平台" />
        <script>var ct = "1778112000"; var nickname = "招采信息";</script>
      </head>
      <body>
        <span id="js_name">招采信息</span>
        <div id="js_content">
          <p>项目编号：ABC-2026-001</p>
          <p>采购人：测试单位</p>
          <p>预算金额：12.5万元</p>
          <a href="https://www.ccgp.gov.cn/cggg/dfgg/gkzb/202605/t20260511_123.htm">阅读原文</a>
          <a href="https://example.com/files/tender.pdf">附件下载</a>
        </div>
      </body>
    </html>
    """

    article = parse_wechat_article(html, "https://mp.weixin.qq.com/s/demo")

    assert article.title == "某项目采购公告"
    assert article.account_name == "招采信息"
    assert article.project_number == "ABC-2026-001"
    assert article.original_links[0].url == "https://www.ccgp.gov.cn/cggg/dfgg/gkzb/202605/t20260511_123.htm"
    assert article.attachment_links[0].url == "https://example.com/files/tender.pdf"


def test_build_tender_payload_prefers_original_notice_url() -> None:
    html = """
    <html>
      <head><meta property="og:title" content="浙江某系统招标公告" /></head>
      <body>
        <div id="js_content">
          <p>招标人：测试公司</p>
          <p>投标截止时间：2026年5月20日 09:30</p>
          <a href="https://ggzy.zj.gov.cn/jyxx/notice.html">公告详情</a>
        </div>
      </body>
    </html>
    """

    class Source:
        id = "source-id"
        name = "微信公众号公开文章"

    article = parse_wechat_article(html, "https://mp.weixin.qq.com/s/demo")
    article.original_links.insert(
        0,
        LinkCandidate(url="https://ggzy.zj.gov.cn/jyxx/detail?infoid=12345", label="notice detail", score=99),
    )
    payload = build_tender_payload(article, Source())

    assert payload["source_url"] == "https://ggzy.zj.gov.cn/jyxx/detail?infoid=12345"
    assert payload["announcement_type"] == "招标公告"
    assert payload["region_name"] == "浙江省"
    assert payload["status"] == "报名中"


def test_build_tender_payload_does_not_use_company_tender_homepage_as_source_url() -> None:
    article = SimpleNamespace(
        url="https://mp.weixin.qq.com/s/demo",
        title="Example procurement notice",
        account_name="source account",
        publish_time=None,
        content_text="Project number: ABC-2026-001",
        original_links=[
            LinkCandidate(url="https://supplier.example.com/tender", label="tender portal", score=8),
        ],
        attachment_links=[],
        project_number="ABC-2026-001",
    )

    class Source:
        id = "source-id"
        name = "wechat source"

    with pytest.raises(ValueError, match="original notice detail URL is required"):
        build_tender_payload(article, Source())
    assert first_original_notice_url(article.original_links) is None


def test_notice_detail_url_detection_rejects_list_pages() -> None:
    assert source_url_looks_like_notice_detail("https://www.ccgp.gov.cn/cggg/dfgg/gkzb/202605/t20260511_123.htm")
    assert source_url_looks_like_notice_detail("https://example.com/tender/detail?id=123")
    assert source_url_looks_like_notice_detail("https://ctbpsp.com/#/bulletinDetail?uuid=abc123")
    assert source_url_looks_like_notice_detail(
        "https://ygp.gdzwfw.gov.cn/ggzy-portal/#/44/new/jygg/v3/D?"
        "noticeId=8a7e9dd09d47ff2e019e15501a36387&projectCode=SWZB2026002&bizCode=3831&siteCode=441200"
    )
    assert source_url_looks_like_notice_detail("https://cgci.china-tender.com.cn/zbfw/123099.jhtml")
    assert source_url_looks_like_notice_detail("https://www.chinayanghe.com/service/zbxx/zhaobiao/7545.html")
    assert not source_url_looks_like_notice_detail("https://example.com/tender")
    assert not source_url_looks_like_notice_detail("https://ggzy.zj.gov.cn/jyxx/notice.html")
    assert not source_url_looks_like_notice_detail("https://supplier.example.com/#/login#item-a1b2c3")
    assert not source_url_looks_like_notice_detail(
        "https://ygp.gdzwfw.gov.cn/ggzy-portal/#/441226/jygg/v3/SWZB2026002/D/3831?"
        "rowGuid=8a7e9dd09d47ff2e019e15501a36387"
    )
    assert not source_url_looks_like_notice_detail(
        "https://ecp.sgcc.com.cn/ecp2.0/portal/#/doc/doci-bid/2605126205284697_2018032700291334"
    )
    assert not source_url_looks_like_notice_detail("https://b2b.10086.cn/mvp/notices/202605090004")


def test_llm_source_candidate_requires_manual_connection_before_sync() -> None:
    candidate = SimpleNamespace(
        evidence={
            "signals": ["llm source candidate", "title match"],
            "llm_reason": "公众号文章没有明确原公告链接，模型推断该平台可能是来源。",
            "sync_ready": True,
        }
    )

    assert candidate_has_llm_evidence(candidate)


def test_rule_source_candidate_can_be_auto_connected() -> None:
    candidate = SimpleNamespace(
        evidence={
            "signals": ["syncable_source_config", "notice detail pattern"],
            "sync_ready": True,
        }
    )

    assert not candidate_has_llm_evidence(candidate)


@pytest.mark.asyncio
async def test_enrich_original_notice_links_searches_when_only_generic_source_page(monkeypatch) -> None:
    article = SimpleNamespace(
        url="https://mp.weixin.qq.com/s/demo",
        title="Example procurement notice",
        content_text="Project number: ABC-2026-001",
        project_number="ABC-2026-001",
        original_links=[LinkCandidate(url="https://supplier.example.com/tender", label="tender portal", score=8)],
    )

    async def fake_resolve(_article):
        return [LinkCandidate(url="https://supplier.example.com/tender/detail?id=ABC-2026-001", score=96)]

    async def fake_validate_source_url(url, **_kwargs):
        return SimpleNamespace(final_url=url, status_code=200, title="ABC-2026-001 notice")

    monkeypatch.setattr(
        "app.services.wechat_mp_public_import.resolve_original_notice_links",
        fake_resolve,
    )
    monkeypatch.setattr(
        "app.services.wechat_mp_public_import.validate_source_url",
        fake_validate_source_url,
    )

    await enrich_original_notice_links(article)

    assert first_original_notice_url(article.original_links) == "https://supplier.example.com/tender/detail?id=ABC-2026-001"


@pytest.mark.asyncio
async def test_public_import_discovers_source_when_brief_article_has_no_original_notice(monkeypatch) -> None:
    article = SimpleNamespace(
        url="https://mp.weixin.qq.com/s/demo",
        title="Brief procurement notice",
        account_name="brief account",
        publish_time=None,
        content_text="Project number: ABC-2026-001. Procurement notice summary only.",
        original_links=[],
        attachment_links=[],
        project_number="ABC-2026-001",
    )
    source = SimpleNamespace(
        id="source-1",
        name="brief account",
        region="全国",
        industry="招投标",
        owner="数据运营",
        priority=3,
    )
    link = SimpleNamespace(id="link-1", original_notice_candidates=[])
    discovered = {}

    async def fake_fetch_article(self, _client, _url, _timeout_seconds=20):
        return article

    async def fake_enrich(_article):
        return None

    async def fake_get_link_by_url(self, _db, _url):
        return None

    async def fake_ensure_source(self, _db, **_kwargs):
        return source

    async def fake_mark_link_failed(self, _db, _url, _source, _error, _existing, _article):
        return link

    async def fake_replace_notice_candidates(self, _db, _link, _candidates):
        return None

    async def fake_discover(self, _db, article_arg, source_arg, link_arg):
        discovered["article"] = article_arg
        discovered["source"] = source_arg
        discovered["link"] = link_arg
        return []

    monkeypatch.setattr(WechatMpPublicImportService, "_fetch_article", fake_fetch_article)
    monkeypatch.setattr("app.services.wechat_mp_public_import.enrich_original_notice_links", fake_enrich)
    monkeypatch.setattr(WechatMpPublicImportService, "_get_link_by_url", fake_get_link_by_url)
    monkeypatch.setattr(WechatMpPublicImportService, "_ensure_source", fake_ensure_source)
    monkeypatch.setattr(WechatMpPublicImportService, "_mark_link_failed", fake_mark_link_failed)
    monkeypatch.setattr(WechatMpPublicImportService, "_replace_notice_candidates", fake_replace_notice_candidates)
    monkeypatch.setattr(
        "app.services.wechat_mp_public_import.SourceDiscoveryService.discover_from_wechat_article",
        fake_discover,
    )

    result = await WechatMpPublicImportService().import_links(
        object(),
        WechatMpPublicImportRequest(
            links=["https://mp.weixin.qq.com/s/demo"],
            source_name="brief account",
            auto_detect_account=True,
            skip_existing=True,
            region="全国",
            industry="招投标",
            owner="数据运营",
            priority=3,
            fetch_timeout_seconds=5,
        ),
    )

    assert result.failed == 1
    assert discovered == {"article": article, "source": source, "link": link}


@pytest.mark.asyncio
async def test_original_notice_validation_rejects_redirect_to_list_page(monkeypatch) -> None:
    async def fake_validate_source_url(_url, **_kwargs):
        return SimpleNamespace(
            final_url="https://supplier.example.com/tender/list.html",
            status_code=200,
            title="Tender list",
        )

    monkeypatch.setattr(
        "app.services.wechat_mp_public_import.validate_source_url",
        fake_validate_source_url,
    )

    links = await validate_original_notice_link_candidates(
        [LinkCandidate(url="https://supplier.example.com/tender/detail?id=ABC-2026-001", score=96)]
    )

    assert first_original_notice_url(links) is None
    assert links[0].url == "https://supplier.example.com/tender/list.html"
    assert links[0].notice_detail_validated is False


@pytest.mark.asyncio
async def test_original_notice_validation_keeps_final_detail_url(monkeypatch) -> None:
    async def fake_validate_source_url(_url, **_kwargs):
        return SimpleNamespace(
            final_url="https://supplier.example.com/tender/detail?id=ABC-2026-001",
            status_code=200,
            title="ABC-2026-001 notice",
        )

    monkeypatch.setattr(
        "app.services.wechat_mp_public_import.validate_source_url",
        fake_validate_source_url,
    )

    links = await validate_original_notice_link_candidates(
        [LinkCandidate(url="https://supplier.example.com/redirect?id=ABC-2026-001", score=96)]
    )

    assert first_original_notice_url(links) == "https://supplier.example.com/tender/detail?id=ABC-2026-001"
    assert links[0].notice_detail_validated is True


@pytest.mark.asyncio
async def test_original_notice_validation_uses_configured_tls_policy(monkeypatch) -> None:
    captured = {}

    async def fake_validate_source_url(_url, **kwargs):
        captured.update(kwargs)
        return SimpleNamespace(
            final_url="https://supplier.example.com/tender/detail?id=ABC-2026-001",
            status_code=200,
            title="ABC-2026-001 notice",
            body_text="procurement notice ABC-2026-001",
        )

    monkeypatch.setenv("COLLECTOR_VERIFY_TLS", "false")
    get_settings.cache_clear()
    monkeypatch.setattr(
        "app.services.wechat_mp_public_import.validate_source_url",
        fake_validate_source_url,
    )

    try:
        links = await validate_original_notice_link_candidates(
            [LinkCandidate(url="https://supplier.example.com/tender/detail?id=ABC-2026-001", score=96)]
        )
    finally:
        get_settings.cache_clear()

    assert captured["verify_tls"] is False
    assert links[0].validation_evidence["verify_tls"] is False


@pytest.mark.asyncio
async def test_original_notice_validation_rejects_detail_page_with_unrelated_content(monkeypatch) -> None:
    async def fake_validate_source_url(_url, **_kwargs):
        return SimpleNamespace(
            final_url="https://supplier.example.com/tender/detail?id=OTHER-2026-001",
            status_code=200,
            title="OTHER-2026-001 notice",
            body_text="采购公告 项目编号：OTHER-2026-001 项目名称：完全不同的服务采购项目。",
        )

    monkeypatch.setattr(
        "app.services.wechat_mp_public_import.validate_source_url",
        fake_validate_source_url,
    )
    article = SimpleNamespace(
        title="ABC-2026-001 测试服务采购公告",
        project_number="ABC-2026-001",
    )

    links = await validate_original_notice_link_candidates(
        [LinkCandidate(url="https://supplier.example.com/tender/detail?id=OTHER-2026-001", score=96)],
        article,
    )

    assert first_original_notice_url(links) is None
    assert links[0].notice_detail_validated is False
    assert links[0].validation_evidence["project_number_match"] is False
    assert "does not match" in links[0].validation_error


@pytest.mark.asyncio
async def test_original_notice_validation_records_content_match_evidence(monkeypatch) -> None:
    async def fake_validate_source_url(_url, **_kwargs):
        return SimpleNamespace(
            final_url="https://supplier.example.com/tender/detail?id=ABC-2026-001",
            status_code=200,
            title="ABC-2026-001 测试服务采购公告",
            body_text="采购公告 项目编号：ABC-2026-001 项目名称：测试服务采购公告。",
        )

    monkeypatch.setattr(
        "app.services.wechat_mp_public_import.validate_source_url",
        fake_validate_source_url,
    )
    article = SimpleNamespace(
        title="ABC-2026-001 测试服务采购公告",
        project_number="ABC-2026-001",
    )

    links = await validate_original_notice_link_candidates(
        [LinkCandidate(url="https://supplier.example.com/tender/detail?id=ABC-2026-001", score=96)],
        article,
    )

    assert first_original_notice_url(links) == "https://supplier.example.com/tender/detail?id=ABC-2026-001"
    assert links[0].notice_detail_validated is True
    assert links[0].validation_evidence["project_number_match"] is True
    assert links[0].validation_evidence["content_meaningful"] is True


@pytest.mark.asyncio
async def test_original_notice_validation_uses_rendered_page_when_static_body_is_shell(monkeypatch) -> None:
    async def fake_validate_source_url(_url, **_kwargs):
        return SimpleNamespace(
            final_url="https://supplier.example.com/tender/detail?id=ABC-2026-001",
            status_code=200,
            title="Loading",
            body_text="Loading...",
        )

    async def fake_render_url_with_browser(_url):
        return SimpleNamespace(
            final_url="https://supplier.example.com/tender/detail?id=ABC-2026-001",
            title="ABC-2026-001 测试服务采购公告",
            body_text="采购公告 项目编号：ABC-2026-001 项目名称：测试服务采购公告。",
        )

    monkeypatch.setattr(
        "app.services.wechat_mp_public_import.validate_source_url",
        fake_validate_source_url,
    )
    monkeypatch.setattr(
        "app.services.wechat_mp_public_import.render_url_with_browser",
        fake_render_url_with_browser,
    )
    article = SimpleNamespace(
        title="ABC-2026-001 测试服务采购公告",
        project_number="ABC-2026-001",
    )

    links = await validate_original_notice_link_candidates(
        [LinkCandidate(url="https://supplier.example.com/tender/detail?id=ABC-2026-001", score=96)],
        article,
    )

    assert first_original_notice_url(links) == "https://supplier.example.com/tender/detail?id=ABC-2026-001"
    assert links[0].notice_detail_validated is True
    assert links[0].validation_evidence["render_attempted"] is True
    assert links[0].validation_evidence["project_number_match"] is True


def test_original_notice_final_url_preserves_spa_hash_detail_after_http_fetch() -> None:
    original = "https://wuliangye.dacaigou.com/#/trade-info-detail?id=123&noticeType=1"
    final = "https://wuliangye.dacaigou.com/"

    assert original_notice_final_url(original, final) == original


def test_public_import_item_returns_explicit_original_notice_url() -> None:
    item = WechatMpPublicImportItem(
        input_url="https://mp.weixin.qq.com/s/demo",
        status="ingested",
        source_url="https://ggzy.zj.gov.cn/jyxx/notice.html",
        original_notice_url="https://ggzy.zj.gov.cn/jyxx/notice.html",
        original_links=["https://ggzy.zj.gov.cn/jyxx/notice.html"],
    )

    assert item.original_notice_url == item.source_url


def test_wechat_link_quality_marks_confirmed_original_notice() -> None:
    item = WechatMpPublicImportItem(
        input_url="https://mp.weixin.qq.com/s/demo",
        status="ingested",
        original_notice_url="https://supplier.example.com/tender/detail?id=ABC-2026-001",
        original_links=["https://supplier.example.com/tender/detail?id=ABC-2026-001"],
        candidates=[
            WechatMpOriginalNoticeCandidateRead(
                url="https://supplier.example.com/tender/detail?id=ABC-2026-001",
                validation_status="accepted",
            )
        ],
    )

    apply_wechat_link_quality(item, status="ingested")

    assert item.quality_status == "confirmed_original"
    assert item.candidate_count == 1
    assert item.accepted_candidate_count == 1


def test_wechat_link_quality_marks_candidate_pending_before_writeback() -> None:
    item = WechatMpPublicImportItem(
        input_url="https://mp.weixin.qq.com/s/demo",
        status="ingested",
        candidates=[
            WechatMpOriginalNoticeCandidateRead(
                url="https://supplier.example.com/tender/detail?id=ABC-2026-001",
                validation_status="unverified",
            )
        ],
    )

    apply_wechat_link_quality(item, status="ingested")

    assert item.quality_status == "candidate_pending"
    assert item.candidate_count == 1
    assert item.accepted_candidate_count == 0


def test_wechat_link_quality_marks_ingested_article_without_original_as_needs_review() -> None:
    item = WechatMpPublicImportItem(
        input_url="https://mp.weixin.qq.com/s/demo",
        status="ingested",
    )

    apply_wechat_link_quality(item, status="ingested")

    assert item.quality_status == "needs_review"


def test_public_import_request_accepts_bulk_article_links() -> None:
    payload = WechatMpPublicImportRequest(
        links=[f"https://mp.weixin.qq.com/s/demo-{index}" for index in range(60)]
    )

    assert len(payload.links) == 60


@pytest.mark.asyncio
async def test_public_source_sync_replays_link_pool_against_same_source(monkeypatch) -> None:
    source = SimpleNamespace(
        id="source-1",
        name="fixture account",
        region="全国",
        industry="招投标",
        owner="数据运营",
        priority=3,
        access_config={},
    )
    links = [
        SimpleNamespace(article_url="https://mp.weixin.qq.com/s/pending"),
        SimpleNamespace(article_url="https://mp.weixin.qq.com/s/failed"),
    ]
    captured = {}

    class FakeScalarResult:
        def all(self):
            return links

    class FakeResult:
        def scalars(self):
            return FakeScalarResult()

    class FakeDb:
        async def get(self, _model, _id):
            return source

        async def execute(self, _stmt):
            return FakeResult()

        async def commit(self):
            return None

        async def refresh(self, _source):
            return None

    async def fake_import_links(self, _db, payload):
        captured["payload"] = payload
        return WechatMpPublicImportResponse(total=len(payload.links), failed=2, items=[])

    monkeypatch.setattr(WechatMpPublicImportService, "import_links", fake_import_links)

    result = await WechatMpPublicImportService().sync_source(
        FakeDb(),
        "source-1",
        WechatMpPublicSourceSyncRequest(limit=50),
    )

    assert result.total == 2
    assert captured["payload"].source_id == "source-1"
    assert captured["payload"].source_name == "fixture account"
    assert captured["payload"].auto_detect_account is False
    assert captured["payload"].skip_existing is True
    assert [str(url) for url in captured["payload"].links] == [
        "https://mp.weixin.qq.com/s/pending",
        "https://mp.weixin.qq.com/s/failed",
    ]
    assert source.access_config["sync_mode"] == "public_article_links"
    assert source.access_config["link_pool_sync"] is True


def test_original_notice_search_accepts_exact_project_notice_result() -> None:
    article = SimpleNamespace(
        title="金种子酒业新媒体整合营销服务项目公告",
        project_number="XHCGXY202605090034",
    )

    candidate = original_notice_candidate_from_search_result(
        WebSearchResult(
            url="https://www.crpsz.com/notice/123",
            title="XHCGXY202605090034 金种子酒业新媒体整合营销服务项目公告",
            snippet="采购公告",
        ),
        article,
    )

    assert candidate is not None
    assert candidate.url == "https://www.crpsz.com/notice/123"
    assert candidate.score >= 90


def test_original_notice_search_rejects_search_page_and_homepage() -> None:
    article = SimpleNamespace(
        title="2026年999皮炎平社会化营销项目招标公告",
        project_number="SJCGXY202605070023",
    )

    assert (
        original_notice_candidate_from_search_result(
            WebSearchResult(
                url="https://www.baidu.com/s?wd=SJCGXY202605070023",
                title="SJCGXY202605070023 采购公告",
            ),
            article,
        )
        is None
    )
    assert (
        original_notice_candidate_from_search_result(
            WebSearchResult(
                url="https://www.999.com.cn/",
                title="SJCGXY202605070023 2026年999皮炎平社会化营销项目招标公告",
            ),
            article,
        )
        is None
    )


def test_llm_original_notice_queries_include_exact_site_search() -> None:
    article = SimpleNamespace(
        title="金种子酒业新媒体整合营销服务项目公告",
        content_text="采购文件在守正平台发布",
        project_number="XHCGXY202605090034",
    )

    queries = llm_original_notice_queries_from_payload(
        article,
        {
            "source_candidates": [
                {
                    "domains": ["crpsz.com"],
                    "search_queries": ["XHCGXY202605090034 华润守正 金种子酒业"],
                }
            ]
        },
    )

    assert queries[0] == "XHCGXY202605090034 华润守正 金种子酒业"
    assert '"XHCGXY202605090034" site:crpsz.com' in queries


def test_llm_original_notice_candidates_accept_exact_notice_urls_only() -> None:
    article = SimpleNamespace(
        title="ABC-2026-001 测试服务采购公告",
        project_number="ABC-2026-001",
    )

    candidates = llm_original_notice_candidates_from_payload(
        article,
        {
            "source_candidates": [
                {
                    "source_name": "测试采购平台",
                    "exact_notice_urls": [
                        "https://supplier.example.com/tender/detail?id=ABC-2026-001",
                        "https://supplier.example.com/",
                    ],
                    "confidence": 0.91,
                    "reason": "项目编号精确匹配",
                }
            ]
        },
    )

    assert [item.url for item in candidates] == ["https://supplier.example.com/tender/detail?id=ABC-2026-001"]
    assert candidates[0].score == 91
    assert candidates[0].validation_evidence["signals"] == ["LLM exact original notice candidate"]


def test_crpsz_project_number_record_resolves_detail_notice() -> None:
    article = SimpleNamespace(
        title="金种子酒业新媒体整合营销服务项目公告",
        project_number="XHCGXY202605090034",
    )

    candidate = crpsz_candidate_from_record(
        {
            "title": "阜阳金种子酒业销售有限公司新媒体整合营销服务项目公告",
            "xmno": "XHXYGG202605090071",
            "content": "采购项目编号：XHCGXY202605090034",
            "linkurl": "/zbxx/006002/006002001/20260509/XHXYGG202605090071.html",
        },
        article,
    )

    assert candidate is not None
    assert candidate.url == "https://www.crpsz.com/zbxx/006002/006002001/20260509/XHXYGG202605090071.html"
    assert candidate.score >= 95


def test_crpsz_project_number_payload_uses_exact_content_search() -> None:
    payload = crpsz_search_payload("SJCGXY202605070023")

    assert payload["wd"] == "SJCGXY202605070023"
    assert payload["fields"] == "title;content"
    assert payload["noParticiple"] == "1"


def test_wuliangye_notice_search_terms_extract_project_name() -> None:
    article = SimpleNamespace(
        title="仙林酒达人内容种草项目竞争性磋商公告",
        content_text="一、项目基本信息 项目名称：达人内容种草 项目编号：XLYXZ202601",
        project_number="XLYXZ202601",
    )

    terms = wuliangye_notice_search_terms(article)

    assert terms[0] == "达人内容种草"
    assert "仙林酒达人内容种草项目竞争性磋商公告" in terms


def test_wuliangye_project_number_record_resolves_detail_notice() -> None:
    article = SimpleNamespace(
        title="仙林酒达人内容种草项目竞争性磋商公告",
        project_number="XLYXZ202601",
    )

    candidate = wuliangye_candidate_from_record(
        {
            "id": "1495807982686662656",
            "businessName": "达人内容种草竞争性磋商公告",
            "purchaseProjectCode": "XLYXZ202601",
            "tendererName": "宜宾仙林酒类营销有限责任公司",
            "noticeType": 1,
            "publishStatus": 2,
            "systemStatus": None,
        },
        article,
        {"biddingNotice": {"purchaseProjectCode": "XLYXZ202601"}},
    )

    assert candidate is not None
    assert candidate.url == (
        "https://wuliangye.dacaigou.com/#/trade-info-detail?"
        "id=1495807982686662656&noticeType=1&publishStatus=2&systemStatus=false"
    )
    assert candidate.score > 100


def test_wuliangye_project_number_payload_uses_business_name_search() -> None:
    payload = wuliangye_search_payload("达人内容种草")

    assert payload["businessName"] == "达人内容种草"
    assert payload["pageNum"] == 1
    assert payload["noticeType"] is None


def test_source_discovery_finds_luzhou_laojiao_sourcing_site() -> None:
    article = SimpleNamespace(
        title="2026年泸州老窖·国窖1573华北户外大牌类媒体公开寻源",
        content_text="媒体寻源公示网站：https://lzlj.sites.sfcrmapps.cn/index",
        project_number=None,
        original_links=[
            LinkCandidate(
                url="https://lzlj.sites.sfcrmapps.cn/index/TenderProjectDetail?id=demo",
                label="媒体寻源公示网站",
            )
        ],
    )

    drafts = candidate_drafts_from_article(article)

    assert drafts[0].source_name == "泸州老窖广宣项目寻源平台"
    assert drafts[0].source_type == "brand_sourcing"
    assert drafts[0].base_url == "https://lzlj.sites.sfcrmapps.cn/index"


def test_source_discovery_finds_shouzheng_from_text_signal() -> None:
    article = SimpleNamespace(
        title="金种子酒业新媒体整合营销服务项目",
        content_text="采购文件在守正平台发布，不再另行线下提供纸质采购文件。",
        project_number="XHCGXY202605090034",
        original_links=[],
    )

    drafts = candidate_drafts_from_article(article)

    assert drafts[0].source_name == "华润守正采购交易平台"
    assert drafts[0].base_url == "https://www.crpsz.com/"
    assert drafts[0].confidence >= 88


def test_build_source_lookup_url_uses_project_number_and_source_hint() -> None:
    url = build_source_lookup_url("XHCGXY202605090034", "金种子酒业新媒体整合营销服务项目公告")

    assert url is not None
    assert "XHCGXY202605090034" in url
    assert "crpsz.com" in url


def test_source_discovery_infers_enterprise_source_without_original_link() -> None:
    article = SimpleNamespace(
        title="微众银行个金2026年视频创意服务供应商公开招募公告",
        content_text="微众银行拟引入第三方专业视频创意服务商。电子邮箱：*********@webank.com",
        project_number=None,
        original_links=[],
        url="https://mp.weixin.qq.com/s/demo",
    )

    drafts = candidate_drafts_from_article(article)

    assert drafts[0].source_name == "微众银行采购公告来源"
    assert drafts[0].base_url == "https://www.webank.com/"
    assert drafts[0].source_type == "enterprise_sourcing"
    assert drafts[0].confidence >= 78
    assert drafts[0].evidence["sync_ready"] is False
    assert drafts[0].evidence["locator_status"] == "needs_exact_notice_source"
    assert "source_lookup_url" in drafts[0].evidence


def test_source_discovery_infers_dairy_source_from_title_and_masked_email_domain() -> None:
    article = SimpleNamespace(
        title="完达山乳业2026年亲蓓奶粉运营中心抖音推广服务项目采购谈判公告",
        content_text="项目编号：WDSTG2026-016 联系邮箱为：*********@wandashan.com.cn。",
        project_number="WDSTG2026-016",
        original_links=[],
        url="https://mp.weixin.qq.com/s/demo",
    )

    drafts = candidate_drafts_from_article(article)

    assert drafts[0].source_name == "完达山乳业采购公告来源"
    assert drafts[0].base_url == "https://www.wandashan.com.cn/"
    assert candidate_urls_for_domain("wandashan.com.cn")[0] == "https://www.wondersun.com.cn/"
    assert drafts[0].evidence["inferred_email_domain"] == "wandashan.com.cn"
    assert drafts[0].evidence["sync_ready"] is False


def test_parse_llm_source_discovery_payload_accepts_fenced_json() -> None:
    payload = parse_llm_source_discovery_payload(
        """```json
        {"source_candidates":[{"source_name":"WeBank","domains":["webank.com"],"confidence":0.83}]}
        ```"""
    )

    assert payload["source_candidates"][0]["domains"] == ["webank.com"]


def test_llm_source_candidate_domains_expand_to_validatable_urls() -> None:
    article = SimpleNamespace(
        title="WeBank 2026 video service procurement",
        content_text="Contact: tender@webank.com",
        project_number="WB-2026-001",
    )

    drafts = candidate_drafts_from_llm_payload(
        {
            "source_name": "WeBank procurement source",
            "source_type": "enterprise_sourcing",
            "domains": ["webank.com"],
            "confidence": 0.81,
            "search_queries": ["WB-2026-001 WeBank procurement"],
        },
        article,
    )

    assert drafts[0].base_url == "https://www.webank.com/"
    assert drafts[0].confidence == 81
    assert drafts[0].evidence["llm_search_queries"] == ["WB-2026-001 WeBank procurement"]
    assert drafts[0].evidence["sync_ready"] is False


def test_llm_exact_notice_url_becomes_syncable_source_entry() -> None:
    article = SimpleNamespace(
        title="WeBank 2026 video service procurement",
        content_text="",
        project_number="WB-2026-001",
    )

    drafts = candidate_drafts_from_llm_payload(
        {
            "source_name": "WeBank procurement source",
            "source_type": "enterprise_sourcing",
            "exact_notice_urls": ["https://supplier.example.com/tender/detail?id=WB-2026-001"],
            "confidence": 0.92,
            "reason": "exact project number match",
        },
        article,
    )

    assert drafts[0].base_url == "https://supplier.example.com/tender"
    assert drafts[0].confidence == 92
    assert drafts[0].evidence["sync_ready"] is True
    assert drafts[0].evidence["original_notice_url"] == [
        "https://supplier.example.com/tender/detail?id=WB-2026-001"
    ]


def test_connected_discovered_source_gets_generic_sync_config() -> None:
    candidate = SimpleNamespace(
        id="candidate-1",
        domain="supplier.example.com",
        base_url="https://supplier.example.com/tender",
        source_type="enterprise_sourcing",
        sample_project_number="WB-2026-001",
        sample_title="WeBank 2026 video service procurement",
        evidence={"sync_ready": True, "source_lookup_url": "https://www.baidu.com/s?wd=WB-2026-001"},
    )

    config = source_access_config_for_candidate(candidate)

    assert config["entry"] == "discovered_from_wechat_article"
    assert config["list_url"] == "https://supplier.example.com/tender"
    assert config["list_paths"] == ["https://supplier.example.com/tender"]
    assert config["crawl_strategy"] == "generic_html"


def test_commercial_intermediate_candidate_gets_distinct_sync_config() -> None:
    candidate = SimpleNamespace(
        id="candidate-1",
        domain="supplier.example.com",
        base_url="https://supplier.example.com/tender",
        source_type="enterprise_sourcing",
        sample_project_number="WB-2026-001",
        sample_title="WeBank 2026 video service procurement",
        evidence={
            "sync_ready": True,
            "discovery_context": "commercial_intermediate",
            "intermediate_source_url": "https://www.yfbzb.com/inviteBid/detail/20260511_1.html",
            "intermediate_source_name": "commercial platform",
        },
    )

    config = source_access_config_for_candidate(candidate)

    assert config["entry"] == "discovered_from_commercial_intermediate"
    assert config["intermediate_source_url"] == "https://www.yfbzb.com/inviteBid/detail/20260511_1.html"
    assert config["list_url"] == "https://supplier.example.com/tender"


def test_source_discovery_article_from_commercial_tender_keeps_intermediary_out_of_original_links() -> None:
    tender = SimpleNamespace(
        title="WB-2026-001 WeBank video service procurement",
        normalized_text="Buyer: WeBank. Contact: tender@webank.com",
        raw_content="",
        buyer_name="WeBank",
        agency_name=None,
        source_url="https://www.yfbzb.com/inviteBid/detail/20260511_1.html",
        publish_time=None,
    )
    source = SimpleNamespace(id="source-1", name="commercial platform")

    article = source_discovery_article_from_tender(tender, source)
    prompt = build_llm_source_discovery_prompt(article)

    assert article.source_context == "commercial_intermediate"
    assert article.url == ""
    assert article.intermediate_url == "https://www.yfbzb.com/inviteBid/detail/20260511_1.html"
    assert article.original_links == []
    assert article.project_number == "WB-2026-001"
    assert "intermediate_url: https://www.yfbzb.com/inviteBid/detail/20260511_1.html" in prompt
    assert "avoid the current intermediary URL" in prompt


@pytest.mark.asyncio
async def test_source_discovery_validates_exact_notice_and_keeps_source_base(monkeypatch) -> None:
    async def fake_first_valid_source_url(urls):
        assert "https://supplier.example.com/tender/detail?id=WB-2026-001" in urls
        return SimpleNamespace(
            final_url="https://supplier.example.com/tender/detail?id=WB-2026-001",
            status_code=200,
            title="WB-2026-001 notice",
        )

    monkeypatch.setattr("app.services.source_discovery_service.first_valid_source_url", fake_first_valid_source_url)
    draft = SourceCandidateDraft(
        source_name="supplier source",
        source_type="enterprise_sourcing",
        base_url="https://supplier.example.com/tender",
        domain="supplier.example.com",
        confidence=92,
        evidence={"original_notice_url": ["https://supplier.example.com/tender/detail?id=WB-2026-001"]},
    )

    validated = await SourceDiscoveryService()._validated_draft(draft)

    assert validated is not None
    assert validated.base_url == "https://supplier.example.com/tender"
    assert validated.evidence["validated_url"] == "https://supplier.example.com/tender/detail?id=WB-2026-001"
    assert validated.evidence["sync_ready"] is True


def test_source_discovery_marks_exact_notice_path_as_sync_ready() -> None:
    article = SimpleNamespace(
        title="WeBank 2026 video service procurement",
        content_text="",
        project_number="WB-2026-001",
    )

    draft = candidate_from_url(
        "https://www.webank.com/notice/1",
        "notice",
        f"{article.title}\n{article.content_text}",
        article,
    )

    assert draft is not None
    assert draft.base_url == "https://www.webank.com/notice"
    assert draft.evidence["sync_ready"] is True


def test_source_candidate_domain_generation_avoids_double_www() -> None:
    urls = candidate_urls_for_domain("www.webank.com")

    assert urls[0] == "https://www.webank.com/"
    assert all("www.www" not in url for url in urls)


def test_build_source_search_queries_includes_llm_project_and_domain_clues() -> None:
    article = SimpleNamespace(
        title="WeBank 2026 video service procurement",
        content_text="Contact: tender@webank.com",
        project_number="WB-2026-001",
    )

    queries = build_source_search_queries(
        article,
        {"source_candidates": [{"search_queries": ["custom exact query"]}]},
    )

    assert queries[0] == "custom exact query"
    assert any("WB-2026-001" in query for query in queries)
    assert any("webank.com" in query for query in queries)


def test_search_result_relevance_uses_project_number() -> None:
    article = SimpleNamespace(
        title="WeBank 2026 video service procurement",
        content_text="",
        project_number="WB-2026-001",
    )

    assert search_result_relevant_to_article(
        WebSearchResult(url="https://www.webank.com/notice/1", title="WB-2026-001 procurement notice"),
        article,
    )
    assert not search_result_relevant_to_article(
        WebSearchResult(url="https://example.com/notice/2", title="unrelated notice"),
        article,
    )


def test_llm_source_discovery_runs_after_low_confidence_domain_inference() -> None:
    inferred = SimpleNamespace(confidence=78, evidence={"inferred_email_domain": "webank.com"})
    strong = SimpleNamespace(confidence=92, evidence={"matched_url": "https://example.com/notice"})

    assert should_try_llm_source_discovery([inferred])
    assert not should_try_llm_source_discovery([strong])
