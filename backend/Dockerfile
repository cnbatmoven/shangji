ARG PYTHON_IMAGE=python:3.11-slim
FROM ${PYTHON_IMAGE}

ARG SOURCE_RENDER_BROWSER_BUILD=false
ARG PLAYWRIGHT_VERSION=1.60.0

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN if [ "$SOURCE_RENDER_BROWSER_BUILD" = "true" ]; then \
        apt-get update && \
        apt-get install -y --no-install-recommends ca-certificates chromium nodejs && \
        apt-get clean && \
        rm -rf /var/lib/apt/lists/*; \
    fi

COPY backend/app ./app
COPY backend/alembic.ini .
COPY backend/migrations ./migrations
COPY collector/collector ./collector
COPY scripts/render-url.mjs ./scripts/render-url.mjs
COPY scripts/sync-wechat-mp.py /scripts/sync-wechat-mp.py
COPY docs/templates /docs/templates
COPY config/wechat-mp-sources.example.json /config/wechat-mp-sources.example.json

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
