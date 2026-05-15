# 项目测试系统设计

本项目是招投标信息整合平台，风险集中在“多源采集、清洗去重、授权边界、异步任务、搜索索引、附件归档、前端操作闭环”。测试系统不追求一次性覆盖所有边界，而是把核心不变量、历史 bug、真实采集样本持续沉淀成可自动执行的验证层。

## 当前基线

- 后端已有 pytest 测试，覆盖去重、分类、采集增量、部分 connector、微信公众号公开文章导入、授权文案、schema/OpenAPI。
- 后端测试需要固定 `PYTHONPATH`，否则从根目录或 CI 入口容易出现 `ModuleNotFoundError: app`。
- 前端当前只有 `npm run build`，可以完成 TypeScript 与 Vite 构建验证，但没有单元测试、组件测试和 E2E。
- 暂无统一 CI、无数据库迁移验证、无 Redis/OpenSearch/MinIO 集成测试、无真实采集样本回放分层。

## 核心不变量

这些规则应该优先转成测试、监控或人工审查清单：

- 采集结果必须有可追溯的 `source_url`，不能把列表页、登录页、门户首页当作公告详情页。
- 同一公告重复采集不能产生重复商机；去重键和内容 hash 必须稳定。
- 增量采集不能漏掉边界时间点数据，也不能因游标推进过早跳过失败项。
- 授权来源必须区分公开访问、授权账号、过期授权、撤销授权；凭证不出现在 API 响应、日志和前端展示中。
- 微信公众号导入必须优先指向原公告详情；找不到详情页时应失败或进入待处理状态，而不是污染主数据。
- 招标公告质量过滤不能把有效公告误判为泛页面、过期公告或无关资产交易。
- 任务调度要幂等，同一个 due tick 不应重复创建同一任务。
- 归档和保留策略不能删除收藏、审计、原始来源、附件索引等关键追溯字段。
- 前端的搜索、收藏、订阅、任务、来源授权页面必须和后端 API 合约保持一致。

## 分层验证

### L0 一键健康检查

本地和 CI 默认都应先跑快速、无外部依赖的检查：

```powershell
cd backend
.\.venv\Scripts\pytest.exe -q

cd ..\frontend
npm run build
```

后续可以增加根目录脚本 `scripts/test-all.ps1`，统一执行后端快速测试与前端构建。

### L1 纯逻辑单元测试

默认测试应保持快速、无网络、无数据库。继续扩展这些模块：

- `app.services.dedup`
- `app.services.business_category`
- `app.services.subscription_matcher`
- `app.services.source_url_validator`
- `app.services.source_discovery_service` 的 URL 分类与候选源判断
- `app.services.wechat_mp_public_import` 的解析、链接评分、日期/金额提取
- `collector.pipelines.normalize`
- `collector.pipelines.quality`

新增 bug 时优先写回归测试，而不是追求覆盖率数字。

### L2 Connector 合约测试

每个 connector 应有一组离线 fixture，禁止默认测试访问真实网站：

- 输入：保存的 HTML/JSON 响应样本。
- 输出：标准 `RawTender` 字段。
- 合约：`title`、`source_url`、`announcement_type`、`publish_time`、`normalized_text`、`metadata`。
- URL 规则：详情页可接受，列表页/登录页/门户页必须拒绝。
- 增量规则：给定 `since` 或 cursor 后，只返回新数据。

真实网络测试单独标记为 `live_source`，只在人工触发或夜间巡检运行。

### L3 API 合约测试

为 FastAPI 路由增加请求级测试，重点不是测内部实现，而是固定 API 行为：

- `/api/v1/search/tenders` 的分页、过滤、聚合字段。
- `/api/v1/tenders/{id}/favorite` 的幂等性。
- `/api/v1/sources/{id}/authorization/*` 的状态流转。
- `/api/v1/jobs` 的创建、重试、失败状态。
- `/api/v1/schedules/tick` 不重复创建任务。
- `/api/v1/wechat-mp/import-public-links` 的成功、重复、失败、重试。

建议用 `httpx.AsyncClient` 直接测 ASGI app；无数据库路径先用 monkeypatch/fake repository，有数据库路径放入 `integration`。

### L4 集成测试

需要外部依赖的测试单独标记 `integration`，用 docker compose 启动：

- PostgreSQL + Alembic：空库 `upgrade head`，验证模型和迁移一致。
- Redis：JobService 入队、出队、重试、状态更新。
- OpenSearch：索引创建、文档写入、搜索过滤和聚合。
- MinIO：附件下载、对象名、content type、归档状态。

默认开发循环不跑 integration；合并前或夜间跑。

### L5 前端测试

前端建议补三层：

- Vitest：测试 `src/api/client.ts` 的 query 拼接、204 响应、错误处理。
- React Testing Library：测试核心页面空态、加载态、错误态、列表渲染和按钮动作。
- MSW：mock 后端 API，避免组件测试依赖真实服务。

优先页面：

- `TendersPage`
- `SourcesPage`
- `WechatMpPage`
- `JobsPage`
- `SchedulesPage`

### L6 E2E 流程测试

Playwright 只覆盖关键闭环，不追求全页面遍历：

- 打开仪表盘，确认汇总卡片和趋势区域不崩。
- 搜索招标公告，按地区/类型/时间过滤。
- 收藏和取消收藏公告。
- 新增订阅并查看匹配结果。
- 创建来源，启动授权或同步任务。
- 导入微信公众号公开链接，查看导入状态。
- 创建定时任务，手动执行一次。

E2E 使用固定 seed 数据，不访问真实采集源。

### L7 线上样本回放

采集系统的未知 bug 很多来自真实网页变化。建议建立 fixture 回放目录：

```text
tests/fixtures/sources/
  ccgp/
  ggzy/
  gdggzy/
  sgcc/
  yfbzb/
  wechat_mp/
```

当线上采集失败或误判时，保存脱敏后的最小 HTML/JSON 样本，补一个回放测试。这样每个真实 bug 都会变成长期资产。

### L8 Agent 回归工作流

每次 Agent 改代码后，按固定顺序验证：

1. 运行相关单测。
2. 运行后端快速测试。
3. 运行前端构建。
4. 针对 diff 让 Agent 生成边界用例清单。
5. 对修复过的 bug 增加回归测试。
6. 涉及采集、授权、归档、调度、搜索时，必须说明是否需要 integration 或 E2E。

推荐维护 `docs/bug-ledger.md`，记录：

- bug 编号
- 触发条件
- 根因
- 新增测试文件
- 是否需要线上监控

## 优先级路线

### P0 立即补齐

- 固化 pytest 配置，保证 `pytest -q` 可稳定运行。
- 增加根目录一键测试脚本。
- 为前端增加最小 Vitest，先测 `api/client.ts`。
- 为 FastAPI 增加 3 到 5 个 API 合约 smoke tests。

### P1 一周内

- 为每个高价值 connector 建立 fixture 回放测试。
- 增加 Alembic 空库迁移测试。
- 为 Job/Schedule/Authorization 增加状态机测试。
- 建立 `docs/bug-ledger.md`。

### P2 稳定后

- 增加 Playwright E2E。
- 增加 OpenSearch/MinIO/Redis integration 标记测试。
- 增加夜间 `live_source` 巡检，只检查公开源可用性与字段漂移，不写入生产数据。

## 默认测试命令

快速本地验证：

```powershell
cd backend
.\.venv\Scripts\pytest.exe -q
```

前端类型与构建：

```powershell
cd frontend
npm run build
```

未来建议：

```powershell
.\scripts\test-all.ps1
.\backend\.venv\Scripts\pytest.exe -q -m integration
.\backend\.venv\Scripts\pytest.exe -q -m live_source
```

## 增量开发测试规则

以后每次新增或修改功能模块，都必须同时判断它属于哪一类风险，并补相应测试：

- 新增 API：补 API 合约测试，至少覆盖成功响应、关键字段、参数校验或错误码。
- 新增 connector：补离线 fixture 回放测试，保存最小 HTML/JSON 样本，禁止默认测试依赖真实网站。
- 修改清洗、去重、分类、URL 判断：补纯逻辑单测和历史 bug 回归测试。
- 修改授权、任务调度、归档、收藏：补状态机或幂等性测试。
- 修改前端 API client：补 Vitest 请求构造、错误处理和 204 响应测试。
- 修改核心页面：补组件测试；涉及跨页面闭环时补 Playwright E2E。
- 修复线上 bug：先沉淀最小复现，再修复，并在 `docs/bug-ledger.md` 记录触发条件和新增测试。

Agent 做增量开发时，最终回复必须说明：

- 跑了哪些测试命令。
- 哪些风险被测试覆盖。
- 哪些风险仍需要 integration、E2E 或 live_source 验证。

## 重复 Bug 的规则迭代

修复或调查 bug 时，必须检查 `docs/bug-ledger.md`。

- 如果同类 bug 在本项目中第二次出现，必须把它视为“缺失的不变量”。
- 第二次出现时，必须更新或建议更新本项目测试规则，例如本文件、`AGENTS.md`、CI 检查、fixture 模板或测试模板。
- 必须补一个命名清晰的回归测试；如果无法自动化，必须在 bug ledger 记录原因和人工/监控兜底方式。
- 如果该模式具有跨项目通用性，必须在最终回复中建议更新全局 `project-validation-system` skill。
- 不要静默修改全局 skill，除非用户明确要求维护 skill。
## Added Invariant: Confirmed Source URL For Displayed Tenders

Default user-facing tender views (`scope=all` and `scope=useful`) must only return tenders whose `source_url` has a `tender_source_url_reviews` row with `status=valid` and `review_status=resolved`. `scope=raw` is the explicit maintenance/debug escape hatch for inspecting unreviewed or invalid records. Dashboard/workbench counters that navigate to tender lists must use the same search path as the target list. Regression tests should cover the API/search layer and `frontend/e2e/today-navigation.spec.ts`. JS-rendered source platforms should be sampled explicitly with `python .\scripts\live-source-render-smoke.py --api-base-url <api>/api/v1 --limit 3`; unresolved `needs_render` rows should be processed with `.\scripts\render-source-url-queue.ps1 -ApiBaseUrl <api>/api/v1 -Limit 20` so evidence is written back instead of staying as one-off console output. This remains outside default tests because it hits live websites and may launch a browser renderer.

## Added Invariant: WeChat MP Import Uses Original Notice Evidence

The WeChat MP import path must keep public-account articles as provenance and prefer the concrete original announcement URL for ingestion/display. Fixture-backed E2E should cover page load, CSV upload, public article import, original notice candidate display, and link-pool refresh without hitting real WeChat or source websites. Regression tests should include `frontend/e2e/wechat-mp-import.spec.ts` plus API/client tests for upload and JSON error handling.

## Added Invariant: Review Queues Use Server Pagination

Any operator-facing queue or list that displays a backend `total` count must either use server-side `page/page_size` pagination or be explicitly labeled as a recent preview. It must not fetch a fixed `limit` window and then let the frontend table paginate that partial slice as if it were the full queue. Regression coverage should include an API contract test for `page/page_size`, a frontend API-client query serialization test, and a Playwright interaction that clicks page 2 and verifies a second backend page request. This applies especially to source URL reviews, WeChat public article links, discovered source candidates, data-quality queues, jobs, and schedule/log queues when they are presented as full work queues.

## Added Invariant: Browser Renderer Runtime Is Deployment Verified

If `SOURCE_RENDER_BROWSER_ENABLED=true`, the deployed backend and workers must prove the same browser runtime that queue jobs will use. `/api/v1/health/renderer` must launch the configured runtime, not only check package imports. Docker builds that are expected to process `needs_render` queues must set `SOURCE_RENDER_BROWSER_BUILD=true`, expose `SOURCE_RENDER_BROWSER_EXECUTABLE_PATH`, pass `.\scripts\smoke-deploy.ps1 -RequireRenderer`, and run at least one bounded queue sample through `.\scripts\render-source-url-queue.ps1 -Limit 1` before operators rely on the queue. Regression coverage should include pure launch-argument tests and a deployment smoke record; broader source correctness still belongs to `live_source` sampling.
