# Production Hardening Notes

## Auth Boundary

Before exposing the API outside localhost, set:

```powershell
SECURITY_AUTH_ENABLED=true
API_DOCS_ENABLED=false
```

Use one of these modes:

- Reverse proxy / SSO mode: set `SECURITY_PROXY_AUTH_ENABLED=true` and configure `SECURITY_PROXY_TRUSTED_IPS` to the CIDR or IP address of the trusted proxy that sets identity headers.
- Token mode: set role-specific API keys (`SECURITY_ADMIN_API_KEY`, `SECURITY_OPERATOR_API_KEY`, `SECURITY_REVIEWER_API_KEY`, `SECURITY_VIEWER_API_KEY`) and pass the proper key as `Authorization: Bearer ...`.

`VITE_INTERNAL_API_TOKEN` is only acceptable for local development or a small trusted intranet build that is never published broadly. Do not bake it into Docker images. For production, prefer a reverse proxy or SSO gateway that injects `X-Forwarded-User` and `X-Forwarded-Role` after authentication.

Scheduled WeChat MP sync calls the backend API from the job worker. If `SECURITY_AUTH_ENABLED=true`, keep `SECURITY_ADMIN_API_KEY` configured in the backend and workers so the sync subprocess can authenticate its source-create/import requests. External users should still go through the reverse proxy or SSO boundary.

The bundled frontend Nginx clears `X-Forwarded-User` and `X-Forwarded-Role` before proxying `/api/` by default. That prevents clients from spoofing identity headers through the static frontend. If SSO is used, route API traffic through the SSO gateway directly to the backend, or replace the Nginx config with an explicit authenticated gateway config.

## Network Exposure

Do not publish Postgres, Redis, OpenSearch, MinIO, or backend API ports directly to untrusted networks. Keep them on the Docker network and expose only the frontend or the SSO gateway.

For the bundled Compose deployment, layer the production override so infrastructure ports and the raw backend port are removed from the host:

```powershell
docker compose -f docker-compose.yml -f docker-compose.prod.yml --profile app up -d
```

## OpenSearch Security

Production deployments should not run OpenSearch with the security plugin disabled. Start from `.env.production.example`, keep `OPENSEARCH_DISABLE_SECURITY_PLUGIN=false`, and configure both the container bootstrap password and the application credentials:

```powershell
OPENSEARCH_INITIAL_ADMIN_PASSWORD=...
OPENSEARCH_INTERNAL_URL=https://opensearch:9200
OPENSEARCH_USERNAME=admin
OPENSEARCH_PASSWORD=...
OPENSEARCH_VERIFY_CERTS=false
```

`OPENSEARCH_VERIFY_CERTS=false` is only for the bundled self-signed Compose certificate. If you use a managed OpenSearch service or a company-issued certificate, set it to `true`.

## Collector TLS

Keep `COLLECTOR_VERIFY_TLS=true` in production. If a legacy public tender site cannot pass TLS verification, disable it only for a controlled internal run and record the source/reason in operations notes before retrying. Do not leave TLS verification disabled globally for scheduled production collection.

## Browser Renderer

`SOURCE_RENDER_BROWSER_ENABLED` is disabled by default in the production Compose override. Enable it only after the backend, job-worker, and scheduler-worker images include Node.js plus a launchable Chromium runtime and the renderer health check passes.

When enabling browser rendering in production:

```powershell
SOURCE_RENDER_BROWSER_BUILD=true
SOURCE_RENDER_BROWSER_ENABLED=true
SOURCE_RENDER_BROWSER_EXECUTABLE_PATH=/usr/bin/chromium
SOURCE_RENDER_MAX_CONCURRENCY=2
.\scripts\docker-deploy.ps1 -Mode Standard -Production -RequireProductionSafety -RequireRenderer -ApiToken $env:INTERNAL_API_TOKEN
```

Keep `SOURCE_RENDER_MAX_CONCURRENCY` small unless the host has dedicated CPU and memory for browser contexts. JS-rendered tender platforms should be sampled with live source validation before raising this limit.

Process the pending browser-render queue with:

```powershell
.\scripts\render-source-url-queue.ps1 -ApiBaseUrl https://your-host/api/v1 -ApiToken $env:INTERNAL_API_TOKEN -Limit 20
```

That command only selects unresolved `needs_render` source URL reviews and writes the browser-render evidence back into the review table.

For production smoke checks:

```powershell
.\scripts\smoke-deploy.ps1 -ApiBaseUrl https://your-host/api/v1 -FrontendUrl https://your-host -RequireProductionSafety -ApiToken $env:INTERNAL_API_TOKEN
```

The production smoke check fails if auth is disabled, docs are enabled, default passwords are still in use, or proxy auth is enabled without a trusted proxy list.

## Operational Triage

Use the schedule page summary as the first operator view for background health. It surfaces active/failed schedules, currently due tasks, next run time, and the last 24-hour success rate from `/api/v1/schedules/summary`. When a schedule looks stale, open its run history before restarting workers; each run log now includes job start/end time, duration, terminal status, error, and a compact result summary.

For WeChat MP imports, treat `quality_status` as the triage queue:

- `confirmed_original`: safe for normal display because the concrete original announcement detail URL is present.
- `candidate_pending`: review the expanded candidates and accept the real detail URL before relying on it.
- `needs_review`: the article was ingested without a confirmed original announcement and should be corrected through source URL review/manual writeback.
- `article_only` or `failed`: keep as provenance or retry input, not as a confirmed tender source.

When source URL review finds a final URL or an operator has verified the real detail page, use the review drawer's manual writeback action. The backend rejects unsafe URLs and generic list/search/home pages before updating the tender `source_url`.

Run live source checks outside default tests because they hit public websites:

```powershell
.\backend\.venv\Scripts\python.exe .\scripts\live-source-render-smoke.py --api-base-url https://your-host/api/v1 --limit 3 --soft
.\scripts\render-source-url-queue.ps1 -ApiBaseUrl https://your-host/api/v1 -ApiToken $env:INTERNAL_API_TOKEN -Limit 20
```

Use the first command for sampling and the second command to write browser-render evidence back into pending `needs_render` reviews.
The queue command preflights `/api/v1/health/renderer` and stops if the backend runtime has not enabled a working browser renderer, so it will not churn review rows with known-unavailable rendering.
