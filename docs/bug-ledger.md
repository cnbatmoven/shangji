# Bug Ledger

## BUG-20260514-009: Browser source-review queue was not scheduled by default

- Discovered: 2026-05-14
- Impacted modules: schedule defaults, schedule page, scheduler due/retry query, source URL browser review queue
- Failure type: operational workflow gap
- Trigger: rely on daily schedules to process `source_url_reviews.status='needs_render'` after enabling the browser renderer.
- User-visible impact: operators could see hundreds of `needs_render` rows, but no default visible schedule would automatically process them.
- Root cause: `source_url_review` was grouped with hidden review task kinds, so the schedule list/due/retry paths filtered it out and the default templates did not include a browser-render queue task.
- Broken invariant: a queue that is shown as an operator workflow must have a visible default schedule or a clear manual-only label.
- Minimal reproduction: enable browser rendering, create pending `needs_render` reviews, call the default schedule creation endpoint, then inspect `/api/v1/schedules`; before the fix no visible `source_url_review` schedule existed.
- Fix summary: added a visible default `source_url_review` schedule with `render_js=true`, `status=needs_render`, and `review_status=pending`; kept only `data_quality_review` hidden; allowed the schedule API/UI to create and edit source-review schedules with safe default params.
- Regression tests: `backend/tests/test_schedule_defaults.py`, `backend/tests/test_api_contract_smoke.py::test_create_source_url_review_schedule_contract`
- Remaining integration/E2E/live_source risk: Docker scheduler still needs a post-deploy smoke that creates defaults, verifies the visible schedule exists, and runs one render-queue sample against live data.
- Follow-up monitoring: alert when `source_url_reviews.status='needs_render'` remains pending beyond the expected daily schedule window.

## BUG-20260514-008: Docker runtime could not process JS-rendered source review queue

- Discovered: 2026-05-14
- Impacted modules: Docker backend image, source URL browser renderer, source review queue processing, renderer health check
- Failure type: deployment/runtime dependency gap
- Trigger: start the Docker app stack and call `/api/v1/health/renderer` before processing `needs_render` source URL reviews.
- User-visible impact: operators could see a `needs_render` queue, but the deployed backend could not actually open JS-rendered tender detail pages, so queue work stayed pending.
- Root cause: Compose disabled `SOURCE_RENDER_BROWSER_ENABLED` by default for backend workers, the backend image did not include Node/Chromium runtime support, and the renderer script path was resolved from the Python package location instead of the container app root.
- Broken invariant: if browser-render processing is available in the UI/job path, the deployed backend and workers must share a verified browser runtime and the health endpoint must launch the same runtime that jobs will use.
- Minimal reproduction: run the Docker app stack, call `/api/v1/health/renderer`, then run `scripts/render-source-url-queue.ps1` without `-NoRender`; before this fix the health check returned disabled/unavailable and queue processing could not render JS pages.
- Fix summary: made browser rendering opt-in at Docker build/runtime, installed container Chromium plus Node.js without npm/browser downloads, added `SOURCE_RENDER_BROWSER_EXECUTABLE_PATH`, mounted/copied the render script at `/app/scripts`, resolved the render root dynamically, and made `/health/renderer` launch the configured browser rather than only checking package presence.
- Regression tests: `backend/tests/test_rendered_page.py`
- Remaining integration/E2E/live_source risk: Docker image build and live-source render queue still require enough Docker Desktop disk space and should be run against production-like tender data after the image builds successfully.
- Follow-up monitoring: alert when `/health/renderer.status != ok` while `source_url_reviews.status='needs_render'` has pending rows.

## BUG-20260514-007: WeChat source queues reused local pagination over a truncated API window

- Discovered: 2026-05-14
- Impacted modules: WeChat MP source onboarding page, public article link pool, discovered source candidate queue
- Failure type: operator workflow pagination bug
- Trigger: open the WeChat MP page when the article link pool or discovered source queue has more rows than the UI's fixed API `limit`.
- User-visible impact: operators could see the backend `total` count but could only page through the first 80 loaded rows locally, hiding later candidates and article links.
- Root cause: `/wechat-mp/public-links` and `/wechat-mp/discovered-sources` returned only a limited slice while the frontend table used local pagination instead of passing `page/page_size` to the API.
- Broken invariant: operator review queues that expose `total` must use server pagination or explicitly label themselves as a recent preview.
- Minimal reproduction: return `total > 80` from either endpoint while the frontend calls it with `limit=80`, then observe that the table cannot request rows beyond the loaded slice.
- Fix summary: added `page/page_size` to both WeChat list APIs, made both frontend tables controlled by backend pagination, and added API/client/E2E regression coverage.
- Regression tests: `backend/tests/test_api_contract_smoke.py::test_list_public_wechat_links_contract_uses_server_pagination`, `backend/tests/test_api_contract_smoke.py::test_list_discovered_sources_contract_uses_server_pagination`, `backend/tests/test_wechat_mp_public_import.py::test_wechat_public_link_list_uses_server_side_page_window`, `backend/tests/test_wechat_mp_public_import.py::test_discovered_source_candidate_list_uses_server_side_page_window`, `frontend/src/api/client.test.ts`, `frontend/e2e/wechat-mp-import.spec.ts::WeChat MP page uses server pagination for source candidates and article link pool`
- Remaining integration/E2E/live_source risk: pagination visibility is fixed; real WeChat/source-site sync still needs live-source sampling and browser-render checks for JS-rendered official sites.

## BUG-20260514-006: Source review workbench paginated only the first loaded page

- Discovered: 2026-05-14
- Impacted modules: source URL review workbench, maintenance API pagination, frontend table pagination
- Failure type: operator workflow pagination bug
- Trigger: open the source URL review workbench with `review_status=pending` while the backend has 632 pending reviews.
- User-visible impact: the UI showed only 8 pages of 10 rows because it loaded 80 records from the API and then paginated that partial client-side set, hiding most pending announcements from operators.
- Root cause: `/maintenance/source-url-reviews` exposed only a `limit` window, while the Ant Design table used local pagination over that window instead of passing `page/page_size` back to the server.
- Broken invariant: review queues must expose the full filtered count and every page of pending work, not just the first loaded slice.
- Minimal reproduction: call `GET /api/v1/maintenance/source-url-reviews?review_status=pending&limit=80` when the summary shows 632 pending rows, then open `/?view=source-reviews` and observe only 8 client-side pages.
- Fix summary: added server-side `page/page_size` pagination to the source review list API, made the frontend table controlled by backend `total/page/page_size`, and added API/client/E2E regression coverage.
- Regression tests: `backend/tests/test_api_contract_smoke.py::test_list_source_url_review_contract_uses_server_pagination`, `backend/tests/test_source_url_review_service.py::test_source_url_review_list_uses_server_side_page_window`, `frontend/src/api/client.test.ts::serializes server pagination for source URL review lists`, `frontend/e2e/source-url-reviews.spec.ts::source URL review page uses server pagination for the full pending queue`
- Remaining integration/E2E/live_source risk: this fixes queue visibility, but it does not process the `needs_render`/candidate-discovery backlog itself; browser-render runtime and live-source sampling still need their existing operational checks.

## BUG-20260514-005: Concurrent source URL review jobs can duplicate backfill work

- Discovered: 2026-05-14
- Impacted modules: source URL review queue, job runner, tender source quality dashboard
- Failure type: background workflow concurrency gap
- Trigger: enqueue multiple `source_url_review` jobs at the same time while many tenders have no `tender_source_url_reviews` row yet.
- User-visible impact: jobs can scan overlapping unreviewed tenders, so progress is slower than expected and summary counts may change while duplicate jobs finish.
- Root cause: source URL review jobs select unreviewed rows without an atomic claim/lease step.
- Broken invariant: concurrent review jobs should partition pending work or reject/serialize duplicate queue runs.
- Minimal reproduction: create several `source_url_review` jobs with `limit=100` before the first job commits its review rows, then compare each job's scanned count with the net decrease in `unreviewed`.
- Mitigation shipped: the raw tender UI creates one small background review job per click instead of launching many jobs in parallel.
- Fix direction: add a review-queue lease/status claim column or advisory lock so each job claims row IDs before validation, and add a regression test for two workers racing on the same pending set.
- Remaining integration/E2E/live_source risk: the current backfill completed with `unreviewed=0`, but future large imports still need queue-level locking before operators can safely run parallel review workers.

## BUG-20260514-004: Browser-render source validation resolved an incomplete Playwright dependency

- Discovered: 2026-05-14
- Impacted modules: live source renderer, source URL review queue, deployment smoke
- Failure type: runtime dependency resolution
- Trigger: run `scripts/live-source-render-smoke.py` against a JS-rendered Guangdong source URL with browser rendering enabled.
- User-visible impact: ordinary HTTP marked the source as `needs_render`, but the browser renderer could fail before opening the page because the script resolved an incomplete root `playwright` package that lacked `playwright-core`.
- Root cause: `scripts/render-url.mjs` used a static `import 'playwright'`, so Node could select the wrong project-level dependency path instead of the complete frontend Playwright install.
- Broken invariant: browser-render source validation must use the same verified renderer dependency path for health checks, live sampling, and queue processing.
- Minimal reproduction: run `.\backend\.venv\Scripts\python.exe .\scripts\live-source-render-smoke.py --api-base-url http://127.0.0.1:8010/api/v1 --limit 1 --soft` before the fix and inspect the `ERR_MODULE_NOT_FOUND: playwright-core` render evidence.
- Fix summary: changed `render-url.mjs` to resolve Playwright from `frontend/node_modules` first, added `--check`, made `/health/renderer` use that same script check, and made `render-source-url-queue.ps1` stop when the backend renderer is disabled or unavailable.
- Regression tests: `node .\scripts\render-url.mjs --check`, `backend/tests/test_api_contract_smoke.py::test_renderer_health_contract_reports_runtime_status`, live-source render smoke sample.
- Commands run: `node .\scripts\render-url.mjs --check`; `.\backend\.venv\Scripts\python.exe .\scripts\live-source-render-smoke.py --api-base-url http://127.0.0.1:8010/api/v1 --limit 1 --soft`; renderer preflight block check for `render-source-url-queue.ps1`; `.\scripts\test-all.ps1`.
- Remaining integration/E2E/live_source risk: the local Python-rendered sample is valid after browser rendering, but the currently running Docker backend reports `/health/renderer` as disabled, so production queue processing still requires an image/runtime with Node + Playwright and `SOURCE_RENDER_BROWSER_ENABLED=true`.
- Follow-up monitoring: alert on renderer health status other than `ok` when the render queue has pending `needs_render` rows.
- Test-rule update needed: live-source tooling should have a dependency-only preflight command and queue processors should fail fast when required runtime features are unavailable.

## BUG-20260514-003: Deployment and source-render validation lacked one-command release evidence

- Discovered: 2026-05-14
- Impacted modules: Docker deployment scripts, production docs, source URL review queue, WeChat MP frontend import flow
- Failure type: release validation gap
- Trigger: prepare an internal deployment in a network that cannot reach Docker Hub, then try to prove the latest image, JS-rendered source URL review, and WeChat MP import flow are all working.
- User-visible impact: operators could run old containers by accident, `needs_render` source URL reviews stayed as manual samples instead of a processable queue, and the WeChat MP page had no browser-level regression for CSV upload plus article-link import.
- Root cause: build/up/smoke commands were spread across docs, source URL review filtering only supported broad review runs, and frontend coverage stopped at API-client tests.
- Broken invariant: release validation must have a single deploy command that can target standard, production, and local-cache paths; browser-render source URL checks must be batchable by status; WeChat MP import must have an offline E2E fixture.
- Minimal reproduction: run Docker deployment by copying commands from docs in a Docker Hub-blocked network; call source URL review run when only unresolved `needs_render` rows should be processed; edit WeChat MP page behavior without an E2E test.
- Fix summary: added `scripts/docker-deploy.ps1` with Standard/LocalCache/Production modes and `-PlanOnly`, updated Docker deployment docs, added `status` and `review_status` filters to source URL review runs and job params, added `scripts/render-source-url-queue.ps1`, documented the render queue, added WeChat MP page test ids, and added a Playwright fixture for CSV upload plus public article import.
- Regression tests: `backend/tests/test_api_contract_smoke.py::test_run_source_url_render_queue_contract`, `backend/tests/test_job_runner.py::test_source_url_review_job_passes_render_queue_filters`, `frontend/e2e/wechat-mp-import.spec.ts`
- Commands run: `.\scripts\docker-deploy.ps1 -Mode LocalCache -Production -NoBuild -NoSmoke -PlanOnly`; `docker compose -f docker-compose.yml -f docker-compose.prod.yml --profile app config`; `docker compose -f docker-compose.yml -f docker-compose.local-cache.yml -f docker-compose.prod.yml --profile app config`; `.\backend\.venv\Scripts\pytest.exe tests/test_api_contract_smoke.py::test_run_source_url_review_contract tests/test_api_contract_smoke.py::test_run_source_url_render_queue_contract tests/test_job_runner.py::test_source_url_review_job_passes_render_queue_filters -q`; `PLAYWRIGHT_PORT=5191 PLAYWRIGHT_REUSE_SERVER=false npm run test:e2e -- wechat-mp-import.spec.ts`; `.\scripts\test-all.ps1`; `.\scripts\docker-build.ps1 -Mode Standard -Services backend,frontend` failed at Docker Hub OAuth token fetch.
- Remaining integration/E2E/live_source risk: complete Docker image build/up still requires reachable base images or preloaded local-cache images; render queue still needs a real browser-enabled live-source run against production-like tender data; WeChat MP E2E uses fixtures and does not prove real WeChat/official-source website availability.
- Follow-up monitoring: track `source_url_reviews.status='needs_render'` age/count, deployment smoke failures, and WeChat MP import failures by source/account.
- Test-rule update needed: release scripts should expose a dry-run/plan mode, and critical admin workflows should have at least one fixture-backed E2E before production rollout.

## BUG-20260514-002: Sensitive operational endpoints and import helpers were too easy to misuse

- Discovered: 2026-05-14
- Impacted modules: API authorization boundary, WeChat MP import, scheduled/import scripts, Guangdong public resource connector, production deployment config
- Failure type: security and ingestion hardening gap
- Trigger: enable internal auth and let viewer users read operational config/log endpoints; run import scripts against authenticated API without a token; upload the same WeChat CSV filename more than once; parse Guangdong public resource v0 rows; deploy with broad production frontend connect-src.
- User-visible impact: low-privilege users could see operational state that should be reviewer/operator/admin-only, batch scripts could fail with 401 in production, CSV uploads could overwrite previous imports, a gdggzy v0 row could crash source URL generation, and upload/API errors could surface as raw JSON.
- Root cause: safe HTTP methods were treated as viewer-readable before path-specific sensitivity was considered; helper scripts did not consistently attach internal Bearer tokens; uploaded CSV names were deterministic; the gdggzy v0 branch referenced an unset site variable; production Nginx did not bound upload size at the edge.
- Broken invariant: sensitive operational state must be protected by its own role even on GET; every internal API helper must support the same token environment convention; user-supplied filenames must never decide storage identity; connector URL generation must be fixture-replayable for every supported API edition.
- Minimal reproduction: call `GET /api/v1/wechat-mp/config` or `/api/v1/jobs` as viewer; run CSV/seed/collector helper with `SECURITY_*_API_KEY` set and check the Authorization header; upload `../articles.csv` twice; parse a gdggzy v0 row without `site`; return `{ "detail": "..." }` from CSV upload.
- Fix summary: added path-specific read roles before the safe-method fallback, redacted WeChat source URL tokens from HTTP errors, taught collector/import/seed/smoke scripts to attach internal tokens, made CSV uploads unique and basename-sanitized, fixed gdggzy v0 source URL site extraction, formatted CSV upload JSON errors, limited Nginx upload size, tightened production CSP connect-src, added `no-new-privileges` to production Compose services, and stopped Docker preflight warnings from leaking a nonzero native exit code.
- Regression tests: `backend/tests/test_security_boundary.py::test_viewer_cannot_read_sensitive_config_or_job_lists`, `backend/tests/test_sync_wechat_mp_script.py::test_wechat_http_errors_redact_url_tokens`, `backend/tests/test_script_api_auth.py`, `backend/tests/test_gdggzy_links.py::test_gdggzy_v0_source_url_uses_site_code_without_crashing`, `backend/tests/test_wechat_mp_service.py::test_uploaded_csv_uses_unique_safe_names`, `frontend/src/api/client.test.ts::formats JSON errors for CSV uploads`
- Commands run: `.\backend\.venv\Scripts\pytest.exe tests/test_security_boundary.py tests/test_sync_wechat_mp_script.py tests/test_script_api_auth.py tests/test_gdggzy_links.py tests/test_wechat_mp_service.py -q`; `npm test -- src/api/client.test.ts`; `docker compose -f docker-compose.yml -f docker-compose.prod.yml --profile app config`; `.\scripts\docker-preflight.ps1 -Mode Standard`; `.\scripts\docker-build.ps1 -Services backend,frontend` failed at Docker Hub OAuth token fetch; `.\scripts\test-all.ps1`; `.\backend\.venv\Scripts\python.exe .\scripts\live-source-render-smoke.py --api-base-url http://127.0.0.1:8010/api/v1 --limit 1 --no-render --soft`
- Remaining integration/E2E/live_source risk: the light live-source sample still reported `needs_render` for a Guangdong JS-rendered detail URL, so this still needs browser-render live sampling against running tender data; it also needs a real authenticated deployment smoke with production API keys, browser E2E for the WeChat MP upload/import path, and Docker image build verification from a network or local-cache setup that can resolve the base images.
- Follow-up monitoring: alert on 401/403 spikes from scheduled/import helpers, CSV upload validation failures, gdggzy connector errors, and source URL review `needs_render`/`needs_review` growth by source.
- Test-rule update needed: treat sensitive GET endpoints as explicit role-bound API contracts, and add fixture replay for every connector API edition branch.

## BUG-20260514-001: Production deployment could enable runtime features without proving their dependencies

- Discovered: 2026-05-14
- Impacted modules: Docker deployment, source URL validation, browser-rendered source review, attachment archiving, LLM-assisted source discovery, WeChat MP scheduled sync, deployment smoke checks
- Failure type: production hardening gap
- Trigger: run the production Compose stack with browser-render source validation enabled, large remote responses, LLM-discovered source candidates, or authenticated scheduled WeChat MP sync.
- User-visible impact: a deployment could appear healthy while JS-render source validation is unavailable; oversized source/attachment responses could consume unnecessary memory; LLM-inferred source candidates could be treated as ready too quickly if future evidence flags were reused; authenticated production sync could return 401 during import/source creation.
- Root cause: production defaults did not force renderer readiness to be explicit, URL/attachment downloads were buffered without a shared size ceiling, worker runtime environment did not fully mirror backend object-storage settings, LLM source-discovery evidence did not have a dedicated manual-review invariant, and the WeChat sync subprocess did not automatically attach the internal admin token.
- Broken invariant: production-only capabilities must have explicit health checks and smoke gates; untrusted remote downloads must be bounded; LLM-inferred source candidates require human confirmation before automatic synchronization; scheduled internal API clients must authenticate when production auth is enabled.
- Minimal reproduction: enable `SOURCE_RENDER_BROWSER_ENABLED=true` in a production image without Node/Playwright and call `/api/v1/health/renderer`; import or archive a response larger than the configured safety ceiling; create a source candidate whose evidence includes LLM signals and let auto-connect run; enable `SECURITY_AUTH_ENABLED=true` then run WeChat MP sync without an API token.
- Fix summary: added `/health/renderer` and renderer smoke gating, disabled browser renderer by default in production Compose, added renderer concurrency and remote-response byte limits, streamed source URL and attachment downloads with caps, mirrored MinIO settings into the scheduler worker, excluded local secrets/runtime data from Docker build context, blocked LLM-evidence source candidates from automatic connection, and made WeChat MP sync attach the configured admin API key to internal API calls.
- Regression tests: `backend/tests/test_api_contract_smoke.py::test_renderer_health_contract_reports_runtime_status`, `backend/tests/test_url_safety.py::test_source_url_validator_rejects_declared_oversize_response`, `backend/tests/test_url_safety.py::test_source_url_validator_rejects_streamed_oversize_response`, `backend/tests/test_attachment_archive_service.py`, `backend/tests/test_wechat_mp_public_import.py::test_llm_source_candidate_requires_manual_connection_before_sync`, `backend/tests/test_sync_wechat_mp_script.py::test_request_json_uses_internal_api_token`, `backend/tests/test_wechat_mp_service.py::test_run_sync_passes_admin_api_key_to_subprocess_env`
- Commands run: `.\backend\.venv\Scripts\pytest.exe tests/test_url_safety.py tests/test_attachment_archive_service.py tests/test_api_contract_smoke.py tests/test_wechat_mp_public_import.py tests/test_source_url_review_service.py -q`; `.\backend\.venv\Scripts\pytest.exe tests/test_wechat_mp_service.py tests/test_sync_wechat_mp_script.py tests/test_job_runner.py::test_wechat_job_uses_runtime_api_base_url_when_schedule_params_are_empty -q`; `.\scripts\test-all.ps1`; `docker compose -f docker-compose.yml -f docker-compose.prod.yml --profile app config`; `docker compose -f docker-compose.yml -f docker-compose.local-cache.yml --profile app config`; `docker compose --profile app build backend job-worker scheduler-worker frontend` failed before Dockerfile execution because Docker Hub OAuth token fetch timed out.
- Remaining integration/E2E/live_source risk: still needs a real production-image renderer smoke with `-RequireRenderer` when browser rendering is intentionally enabled, a broader live-source sample for JS-rendered tender platforms, and a Docker build on a network or registry path that can reach the required base images.
- Follow-up monitoring: alert on renderer health `unavailable`, source review `needs_render` spikes, and attachment archive failures caused by response-size ceilings.
- Test-rule update needed: production feature flags that depend on extra runtime binaries should expose a health endpoint and deployment smoke assertion.

## BUG-20260513-007: Scheduled tasks had no reliable execution evidence and WeChat jobs could not read config in Docker

- Discovered: 2026-05-13
- Impacted modules: scheduler worker, job worker, Docker deployment, WeChat MP scheduled sync, schedule configuration page
- Failure type: background workflow/deployment drift
- Trigger: rely on daily schedule execution in Docker, especially the WeChat MP schedule, after rebuilding containers or running without a persisted `/config/wechat-mp-sources.json`.
- User-visible impact: schedules appeared enabled but looked like they were not executing; WeChat MP scheduled jobs failed with `Config not found: /config/wechat-mp-sources.json`; normal-width schedule table hid the concrete last error.
- Root cause: worker loops did not emit useful logs, scheduler/job worker transient errors could stop or obscure execution, Docker did not mount/copy the config/data/scripts/templates paths required by WeChat sync, and scheduled WeChat jobs could inherit a local `127.0.0.1:8020` API URL from config instead of the Docker runtime API URL.
- Broken invariant: an active schedule must either create a run log and terminal job result when due, or expose a clear operator-facing blocker; Docker app deployment must include backend, job-worker, scheduler-worker, and the file paths required by scheduled jobs.
- Minimal reproduction: run the Docker app without `config/wechat-mp-sources.json`, let the WeChat MP schedule run, then inspect schedule logs; before the fix, Docker logs had no scheduler/job evidence and the task failed on a missing `/config` path.
- Fix summary: added durable worker logging and exception isolation, made scheduled WeChat jobs pass `get_settings().api_base_url`, mounted `/config`, `/data`, `/scripts`, and `/docs/templates` into app containers, copied WeChat sync support files into the backend image, made missing WeChat config validation explicit, surfaced recent schedule result/error in the table, and extended deploy smoke to require Docker workers when requested.
- Regression tests: `backend/tests/test_scheduler_worker.py`, `backend/tests/test_wechat_mp_service.py`, `backend/tests/test_job_runner.py::test_wechat_job_uses_runtime_api_base_url_when_schedule_params_are_empty`, `frontend/e2e/schedules-layout.spec.ts`
- Commands run: `.\backend\.venv\Scripts\pytest.exe tests/test_scheduler_worker.py tests/test_wechat_mp_service.py tests/test_job_runner.py tests/test_api_contract_smoke.py::test_wechat_config_contract_accepts_existing_200_limit tests/test_api_contract_smoke.py::test_wechat_config_contract_reports_invalid_config_as_422 tests/test_api_contract_smoke.py::test_scheduler_tick_rejects_invalid_due_limit_contract -q`; `docker compose build backend job-worker scheduler-worker frontend`; `docker compose up -d backend job-worker scheduler-worker frontend`; `npm run test:e2e -- schedules-layout.spec.ts`; `.\scripts\test-all.ps1`; `npm run test:e2e`; `.\scripts\smoke-deploy.ps1 -ApiBaseUrl http://127.0.0.1:8010/api/v1 -FrontendUrl http://127.0.0.1:5180 -RequireDockerWorkers`; temporary 1-minute OpenSearch schedule smoke proved schedule -> job -> worker -> run log -> cleanup.
- Remaining integration/E2E/live_source risk: WeChat MP live sync still requires a real saved `config/wechat-mp-sources.json` plus credentials or article CSV; current Docker validation correctly reports it missing instead of pretending the schedule can succeed.
- Follow-up monitoring: alert if scheduler tick logs stop for more than two intervals, if `scheduled_task_run_logs.job_status='failed'` increases, or if WeChat validation returns missing config in a deployed environment.
- Test-rule update needed: deployment smoke for background-job features should require both `job-worker` and `scheduler-worker`, and scheduled jobs that depend on files must have a config-mount assertion.

## BUG-20260513-006: Schedule table action column overlapped runtime columns

- Discovered: 2026-05-13
- Impacted modules: schedule configuration page, AntD table layout, frontend API error display
- Failure type: responsive table interaction regression
- Trigger: open schedule configuration at normal desktop width or mobile width while the table includes next-run, last-run, status, retry, error, and action columns.
- User-visible impact: the fixed right action column visually covered the "recent run" area, and narrow screens could show a horizontal scrollbar instead of a coordinated table layout.
- Root cause: `SchedulesPage` mixed `scroll={{ x: 1300 }}`, a fixed right operation column, wide text action buttons, and low-value diagnostic columns in one table. The frontend API client also surfaced JSON error bodies too literally when backend validation failed.
- Broken invariant: the schedule table must not create page-level or table-level horizontal overflow, and operation buttons must remain inside their cell across desktop and mobile breakpoints.
- Minimal reproduction: open `/?view=schedules` with several default schedules at 1440px or 390px viewport and inspect `.ant-table-content.scrollWidth > clientWidth` or `.ant-table-cell-fix-right`.
- Fix summary: removed the fixed right action column, made schedule columns responsive by priority, shortened timestamp display, changed row actions to compact icon buttons with aria labels/tooltips, allowed action wrapping on mobile, and parsed backend JSON `detail/message` errors into readable toast text.
- Regression tests: `frontend/e2e/schedules-layout.spec.ts`, `frontend/src/api/client.test.ts::throws backend detail text for JSON error responses`
- Commands run: `npm run build`; `docker compose build frontend`; `docker compose up -d frontend`; Playwright DOM QA for `http://127.0.0.1:5180/?view=schedules` at 1440px and 390px; `npm run test:e2e`; `.\scripts\test-all.ps1`; `.\scripts\smoke-deploy.ps1 -ApiBaseUrl http://127.0.0.1:8010/api/v1 -FrontendUrl http://127.0.0.1:5180`; `docker compose ps`
- Remaining integration/E2E/live_source risk: no live scheduled job execution was triggered by this UI fix; scheduler semantics were not changed, so production should still rely on existing job-worker/scheduler smoke and schedule run logs for runtime execution verification.
- Follow-up monitoring: keep table overflow assertions for new wide columns or bulk action additions, and surface schedule API validation failures as plain actionable messages.
- Test-rule update needed: core admin tables with fixed/action columns should get a viewport overflow E2E check before release.

## BUG-20260513-005: Subscription hits were transient recent-window calculations

- Discovered: 2026-05-13
- Impacted modules: subscription rules, tender ingestion, notification delivery, subscription page hit counts
- Failure type: missing durable workflow state
- Trigger: open subscription rules or hit drawer after data has moved outside the latest 1000 tender window, or after a collector/import run inserts new matching tenders.
- User-visible impact: "命中" could show a temporary count instead of a durable monitored result, duplicate notifications were not guarded by a persisted match key, and there was no reliable audit trail for whether Feishu/WeCom/email delivery happened.
- Root cause: subscription list and match drawer recalculated against recent tenders at request time; tender ingestion did not persist subscription hit events.
- Broken invariant: every ingested tender must be matched against active subscriptions once, persisted by `(subscription_id, tender_id)`, and notification results must be stored for audit and retry decisions.
- Minimal reproduction: create an active subscription, ingest a matching tender, then call `/api/v1/subscriptions`; before this fix the count depended on a recent-window recalculation instead of a stored match row.
- Fix summary: added `subscription_matches`, wired tender ingestion to `SubscriptionMatchService.match_tender`, made subscription API read persisted counts/pages, added a backfill endpoint, and added Feishu webhook delivery alongside existing WeCom/email support.
- Regression tests: `backend/tests/test_subscription_match_service.py`, `backend/tests/test_api_contract_smoke.py::test_list_subscriptions_contract_uses_persisted_match_summary`, `backend/tests/test_api_contract_smoke.py::test_subscription_matches_contract_returns_persisted_tender_page`, `backend/tests/test_api_contract_smoke.py::test_rebuild_subscription_matches_contract`
- Commands run: from `backend`, `.\.venv\Scripts\pytest.exe tests/test_subscription_match_service.py tests/test_api_contract_smoke.py -q`; from repo root, `.\scripts\test-all.ps1`
- Remaining integration/E2E/live_source risk: real Feishu/WeCom/email webhook/SMTP delivery still needs configured integration verification; production databases must apply migration `0021_subscription_matches` before this path is enabled; live collector/import runs should be sampled to confirm persisted matches are created after ingestion.
- Follow-up monitoring: expose counts for created/skipped/failed subscription match notifications and alert when `notification_status in ('failed', 'partial_failed')` rises.
- Test-rule update needed: workflow/state changes that replace request-time calculations with durable events must assert the persistence key and API read path.

## BUG-20260513-004: WeChat MP page returned 500 when reading an existing 200-limit config

- Discovered: 2026-05-13
- Impacted modules: WeChat MP config API, WeChat MP page load, local dev runtime
- Failure type: config schema/runtime drift
- Trigger: open the WeChat MP page through the local Vite dev proxy (`127.0.0.1:5173` -> backend `127.0.0.1:8020`) while the fallback example config contains `accounts[0].limit = 200`.
- User-visible impact: the page showed `Internal Server Error` toasts on entry and could not load the WeChat MP configuration panel cleanly.
- Root cause: the running local backend still enforced the old `WechatMpAccount.limit <= 100` constraint while the WeChat sync script and example config support larger backfill limits; the GET route let the validation exception surface as a 500.
- Broken invariant: read-only configuration endpoints must accept shipped example/default configs and must not expose validation drift as a generic 500.
- Minimal reproduction: with `config/wechat-mp-sources.example.json` containing `limit: 200`, call `GET /api/v1/wechat-mp/config` on a backend enforcing the old limit.
- Fix summary: kept `WechatMpAccount.limit` aligned with the sync script's 1..1000 range, converted config validation failures on read/validate into explicit 422 responses, restarted local backend, and rebuilt/restarted Docker backend workers.
- Regression tests: `backend/tests/test_api_contract_smoke.py::test_wechat_config_contract_accepts_existing_200_limit`, `backend/tests/test_api_contract_smoke.py::test_wechat_config_contract_reports_invalid_config_as_422`
- Commands run: `.\backend\.venv\Scripts\pytest.exe -q tests/test_api_contract_smoke.py::test_wechat_config_contract_accepts_existing_200_limit tests/test_api_contract_smoke.py::test_wechat_config_contract_reports_invalid_config_as_422`; `.\scripts\test-all.ps1`; browser smoke for `http://127.0.0.1:5173/?view=wechat-mp`; `docker compose build backend job-worker scheduler-worker`; `docker compose up -d backend job-worker scheduler-worker`; `.\scripts\smoke-deploy.ps1 -ApiBaseUrl http://127.0.0.1:8010/api/v1 -FrontendUrl http://127.0.0.1:5180`; `npm run test:e2e`
- Remaining integration/E2E/live_source risk: no live WeChat article import was triggered by this fix; production should still verify the real configured `WECHAT_MP_CONFIG_FILE` path and credentials before scheduled sync.
- Follow-up monitoring: alert or surface a clear admin warning if `/wechat-mp/config` returns 422 so bad config is visible without breaking the whole page.
- Test-rule update needed: config/API contract tests should include shipped example config values when schema limits change.

## BUG-20260513-003: Today/all tender views bypassed confirmed source-url gate

- Discovered: 2026-05-13
- Impacted modules: dashboard summary, tender search, deployment/runtime configuration, background jobs
- Failure type: routing/config drift and missing display quality gate
- Trigger: dashboard "today new" and tender list used created_at filtering, but the display path could still include tenders whose original source URL was unreviewed or invalid; local scripts and WeChat config also still had legacy `8010` defaults.
- User-visible impact: today counters and tender lists could disagree with the actual confirmed announcement set, and source links could still lead to list/home pages if the review result had not been enforced at display time.
- Root cause: source-url review existed as maintenance evidence but was not a default search/display invariant; runtime URLs were spread across frontend, scripts, collector, and Compose.
- Broken invariant: default user-facing tender views must only show tenders whose `source_url` has a resolved valid source-url review; deployment smoke must prove the UI and API are pointed at the intended service.
- Minimal reproduction: create one tender with today's `created_at` and no `tender_source_url_reviews` valid/resolved row, then call `/api/v1/search/tenders?scope=all&created_from=...&created_to=...`.
- Fix summary: added confirmed source-url gate for `scope=all/useful`, kept `scope=raw` as the explicit maintenance escape hatch, changed dashboard today count to use the same search path, centralized runtime URL helpers, added `/api/v1/version`, added job history persistence, added Docker worker/scheduler services, fixed container build context, and added deploy smoke checks.
- Regression tests: `backend/tests/test_search_quality_gate.py`, `backend/tests/test_dashboard_service.py`, `backend/tests/test_job_service.py`, `backend/tests/test_api_contract_smoke.py`, `frontend/src/runtimeConfig.test.ts`, `frontend/e2e/today-navigation.spec.ts`
- Commands run: `.\scripts\test-all.ps1`; `npm run test:e2e`; `.\backend\.venv\Scripts\python.exe -m alembic heads`; `.\backend\.venv\Scripts\python.exe -m alembic upgrade head`; `docker compose --profile app build`; `docker compose --profile app up -d`; `docker compose --profile app config`; `.\scripts\smoke-deploy.ps1`; `python .\scripts\live-source-render-smoke.py --api-base-url http://127.0.0.1:8010/api/v1 --limit 1 --soft`
- Remaining integration/E2E/live_source risk: live_source should be run on a broader sample nightly or before release; browser-render checks are now available as an explicit smoke command.
- Follow-up monitoring: track `source_url_reviews` counts by status and alert when `needs_review`, `needs_render`, or `invalid_source_url` spikes by source.
- Test-rule update needed: project rules should treat "displayed tender search result requires confirmed source_url review" as a named API/display invariant.

用于记录真实 bug、最小复现和新增回归测试。每次修复线上或手工发现的问题，都在这里追加一条。

## 模板

```markdown
## BUG-YYYYMMDD-001：一句话描述

- 发现时间：
- 影响模块：
- 失败类型：
- 触发条件：
- 用户可见影响：
- 根因：
- 被破坏的不变量：
- 最小复现：
- 修复摘要：
- 新增测试：
- 已运行命令：
- 是否需要 integration/E2E/live_source：
- 后续监控：
- 是否需要更新项目/全局测试规则：
```

## 记录

## BUG-20260513-001：表格页面底部出现重复横向滚动条

- 发现时间：2026-05-13
- 影响模块：前端 AntD 表格页面，包括数据源、归档、任务计划、公众号、订阅等宽表页面
- 失败类型：页面布局滚动容器重复
- 触发条件：页面使用 Table 的 `scroll={{ x: ... }}` 横向滚动，同时全局 `.ant-table-wrapper` 也设置 `overflow-x: auto`，宽表渲染时外层和内层各生成一条横向滚动条
- 用户可见影响：表格底部出现两个横向滚动条，分页区域和表格内容滚动体验割裂，部分页面看起来像内容溢出
- 根因：全局表格样式让外层 wrapper 接管横向滚动，和 AntD 内部 `.ant-table-content` 的滚动机制冲突
- 被破坏的不变量：同一个表格区域只能有一个横向滚动容器，页面根节点不能产生全局横向溢出
- 最小复现：打开任务计划或数据源页面，表格配置 `scroll={{ x: 1300 }}` 或更大，同时 `.ant-table-wrapper` 存在横向滚动
- 修复摘要：将 `.ant-table-wrapper` 改为只负责边框、阴影和裁剪；横向滚动统一收敛到 `.ant-table-content`；取消 `.ant-table` 的 `min-width: max-content`，避免表格把外层撑出第二条滚动条
- 新增测试：未新增单测；使用 Playwright 对核心表格页面做 DOM 级横向滚动容器巡检
- 已运行命令：npm run build；Playwright 检查 opportunities、archives、sources、wechat-mp、jobs、schedules、subscriptions、dashboard
- 是否需要 integration/E2E/live_source：不需要 live_source；后续可将“无页面级横向溢出、每个表格最多一个横向滚动容器”沉淀为 Playwright E2E
- 后续监控：新增宽表或修改全局表格样式时，检查 `.ant-table-wrapper` 不再设置横向滚动
- 是否需要更新项目/全局测试规则：建议在项目前端 E2E 规则中增加表格滚动容器断言

## BUG-20260513-002：工作台和核心页面卡片高度不协调

- 发现时间：2026-05-13
- 影响模块：前端工作台、数据看板、商机库移动端筛选区和品类模块
- 失败类型：布局一致性和响应式溢出
- 触发条件：顶层 Row/Col 内的卡片没有统一拉伸规则；工作台面板内部不是 flex 布局；移动端筛选按钮组和公告标签使用内容宽度撑开容器
- 用户可见影响：同一行模块有的高有的矮，工作台看起来不协调；商机库移动端可能出现页面级横向溢出
- 根因：页面级卡片、统计块、自定义 panel 分别维护样式，缺少统一的栅格高度、卡片视觉和移动端收缩约束
- 被破坏的不变量：同一业务区块内的同级卡片应保持统一高度和视觉边界；移动端页面根节点不能横向溢出
- 最小复现：桌面端打开工作台，观察今日待办/商机流转、截止提醒/数据源健康度高度不一致；390px 宽度打开商机库，筛选按钮组撑出页面宽度
- 修复摘要：统一顶层栅格卡片拉伸规则；统一 app 内容区 Card 的边框、阴影和标题区；工作台面板改为 flex 布局并压紧商机流转/健康度内容；数据看板运行摘要改为 2x2 指标面板；移动端限制筛选按钮组和公告标签宽度
- 新增测试：未新增单元测试；使用 Playwright 对 390px、768px、1440px 三个宽度巡检核心页面布局
- 已运行命令：.\scripts\test-all.ps1；Playwright 检查 workbench、dashboard、wechat-mp、sources、opportunities、tenders、archives、schedules、subscriptions
- 是否需要 integration/E2E/live_source：不需要 live_source；建议后续补固定视觉/响应式 E2E，断言页面根节点无横向溢出
- 后续监控：新增页面或新增卡片式模块时，优先复用 `.page-stack`、`.metric-card`、`.workbench-panel` 这套高度和边界规则
- 是否需要更新项目/全局测试规则：建议项目前端 E2E 增加多断点布局巡检

## BUG-20260512-001：原公告链接误指向列表页或不相关详情页

- 发现时间：2026-05-12
- 影响模块：微信公众号导入、公告来源 URL 校验、商机库原公告链接展示
- 失败类型：source_url 质量误判
- 触发条件：微信公众号文章或采集结果只找到招标平台首页/列表页，或页面正文与公告项目编号不一致但 URL 中含有项目编号
- 用户可见影响：点击原公告链接会进入列表页、首页或错误公告，无法追溯真实源公告
- 根因：历史校验只做可访问性和弱详情页判断，项目编号/标题匹配时把 URL 本身也纳入正文证据
- 被破坏的不变量：入库公告的 source_url 必须指向真实公告详情页，正文证据必须与公告项目匹配
- 最小复现：正文为 OTHER-2026-001 的详情页，待校验公告为 ABC-2026-001，且 source_url 中包含 ABC-2026-001
- 修复摘要：新增 tender_source_url_reviews 复核队列；批量复检按未检查和最久未检查优先推进；项目编号/标题匹配仅使用页面标题和正文，不再使用 URL 充当正文证据
- 新增测试：backend/tests/test_source_url_review_service.py::test_source_url_review_flags_unrelated_detail_content
- 已运行命令：.\scripts\test-all.ps1；Playwright 冒烟打开 /?view=source-url-review
- 是否需要 integration/E2E/live_source：需要 live_source 夜间抽样，覆盖反爬、登录、JS 渲染和跳转后列表页
- 后续监控：关注 source_url_reviews 中 invalid_source_url、needs_review、needs_render 的增长和来源分布
- 是否需要更新项目/全局测试规则：项目测试规则已包含 source_url 不变量；后续可补固定 Playwright E2E
