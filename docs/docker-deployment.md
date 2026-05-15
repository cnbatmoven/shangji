# Docker Deployment Fallbacks

This project supports three Docker deployment paths. Use the first one when Docker Hub is reachable. Use the mirror or local-cache paths in restricted networks.

## 1. Standard Path

```powershell
Copy-Item .env.example .env
.\scripts\docker-preflight.ps1 -Mode Standard -CheckRegistry
.\scripts\docker-deploy.ps1 -Mode Standard
```

If the registry check fails with `failed to fetch oauth token` or timeout errors, the current network cannot reach Docker Hub reliably. Switch to the mirror path or local-cache path.

## 2. Mirror / Private Registry Path

Set image variables in `.env` before building. The exact mirror prefix depends on your company registry.

```powershell
PYTHON_IMAGE=registry.example.com/library/python:3.11-slim
NODE_IMAGE=registry.example.com/library/node:22-alpine
NGINX_IMAGE=registry.example.com/library/nginx:1.27-alpine
POSTGRES_IMAGE=registry.example.com/library/postgres:16-alpine
REDIS_IMAGE=registry.example.com/library/redis:7-alpine
OPENSEARCH_IMAGE=registry.example.com/opensearchproject/opensearch:2.15.0
MINIO_IMAGE=registry.example.com/minio/minio:RELEASE.2024-07-16T23-46-41Z
```

Then run:

```powershell
.\scripts\docker-preflight.ps1 -Mode Standard -CheckRegistry
.\scripts\docker-deploy.ps1 -Mode Standard
```

This keeps the normal Compose workflow, but the base/runtime images come from your registry instead of Docker Hub.

## 3. Local Cache Path

Use this when the machine already has usable local images but cannot reach Docker Hub. This is mainly for internal development, emergency validation, or air-gapped deployment after images were loaded with `docker load`.

Required local images by default:

```text
shangji-backend:latest
shangji-frontend:latest
node:22-bookworm-slim
postgres:16-alpine
redis:7-alpine
opensearchproject/opensearch:2.15.0
minio/minio:RELEASE.2024-07-16T23-46-41Z
```

If you also build the `collector` profile, add `shangji-collector:latest` or set `LOCAL_COLLECTOR_PYTHON_IMAGE`.

If your local image names differ, override these in `.env`:

```powershell
LOCAL_BACKEND_PYTHON_IMAGE=your-local-backend-base:tag
LOCAL_COLLECTOR_PYTHON_IMAGE=your-local-collector-base:tag
LOCAL_NODE_IMAGE=your-local-node:tag
LOCAL_NGINX_IMAGE=your-local-nginx:tag
```

Build with the local-cache override:

```powershell
.\scripts\docker-preflight.ps1 -Mode LocalCache
.\scripts\docker-deploy.ps1 -Mode LocalCache
```

Equivalent raw Compose command:

```powershell
docker compose -f docker-compose.yml -f docker-compose.local-cache.yml --profile app build backend frontend
```

## Export / Import Images

On a machine that can pull images:

```powershell
docker pull python:3.11-slim
docker pull node:22-alpine
docker pull nginx:1.27-alpine
docker pull postgres:16-alpine
docker pull redis:7-alpine
docker pull opensearchproject/opensearch:2.15.0
docker pull minio/minio:RELEASE.2024-07-16T23-46-41Z
docker save -o shangji-base-images.tar python:3.11-slim node:22-alpine nginx:1.27-alpine postgres:16-alpine redis:7-alpine opensearchproject/opensearch:2.15.0 minio/minio:RELEASE.2024-07-16T23-46-41Z
```

On the restricted machine:

```powershell
docker load -i shangji-base-images.tar
.\scripts\docker-preflight.ps1 -Mode Standard
.\scripts\docker-deploy.ps1 -Mode Standard
```

## Production Override Path

The production override removes raw infrastructure ports and expects the frontend or an SSO gateway to be the exposed entrypoint. Run the full build/up/smoke chain with:

```powershell
Copy-Item .env.production.example .env
# Edit .env: replace every placeholder secret, registry, public URL, and trusted proxy CIDR.
.\scripts\docker-deploy.ps1 -Mode Standard -Production -RequireProductionSafety -ApiToken $env:INTERNAL_API_TOKEN
```

In a restricted network with preloaded local images:

```powershell
.\scripts\docker-deploy.ps1 -Mode LocalCache -Production -RequireProductionSafety -ApiToken $env:INTERNAL_API_TOKEN
```

To verify what the script will execute without touching Docker:

```powershell
.\scripts\docker-deploy.ps1 -Mode LocalCache -Production -NoBuild -NoSmoke -PlanOnly
```

The production smoke check now also requires OpenSearch credentials when `OPENSEARCH_DISABLE_SECURITY_PLUGIN=false`.
For the bundled Compose service, set:

```powershell
OPENSEARCH_INITIAL_ADMIN_PASSWORD=...
OPENSEARCH_INTERNAL_URL=https://opensearch:9200
OPENSEARCH_USERNAME=admin
OPENSEARCH_PASSWORD=...
OPENSEARCH_VERIFY_CERTS=false
```

If your company provides an external managed OpenSearch endpoint, point `OPENSEARCH_INTERNAL_URL` and `OPENSEARCH_URL` to that endpoint and use the managed service credentials instead of the bundled admin password.

## Notes

- Do not bake `VITE_INTERNAL_API_TOKEN` into Docker images. Use reverse proxy / SSO mode for production; see `docs/production-hardening.md`.
- Production should use a controlled registry, pinned image tags, and non-default secrets.
- The local-cache path proves Dockerfile and build context compatibility, but it is not a substitute for a clean production build from approved base images.
- Browser-rendered source URL validation is off by default in `docker-compose.prod.yml`. For real source-review queue processing, build the backend with `SOURCE_RENDER_BROWSER_BUILD=true` and run with `SOURCE_RENDER_BROWSER_ENABLED=true`; the Docker image installs Node.js plus Chromium at `/usr/bin/chromium`, and Compose passes that through `SOURCE_RENDER_BROWSER_EXECUTABLE_PATH`. Deployment smoke should include `.\scripts\smoke-deploy.ps1 -RequireRenderer` or `.\scripts\docker-deploy.ps1 ... -RequireRenderer`.
- The Docker build context intentionally excludes local `.env`, `data/`, `storage/`, `tmp/`, and the editable WeChat source config. Mount runtime data/config through Compose instead of copying them into images.
