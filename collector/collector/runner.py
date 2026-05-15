import argparse
import asyncio
import json
import os
import sys
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict

from collector.api_client import TenderApiClient
from collector.connectors.base import FetchContext
from collector.pipelines.normalize import normalize_raw_tender
from collector.pipelines.quality import filter_normalized_tenders
from collector.registry import get_connector


def json_default(value: Any) -> str:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return str(value)


async def run(
    source: str,
    pages: int,
    limit: int,
    ingest: bool,
    api_base_url: str,
    source_id: str = "",
    source_name: str = "",
    base_url: str = "",
    metadata: Dict[str, str] = None,
) -> None:
    connector = get_connector(source)
    metadata = metadata or {}
    metadata.update({"pages": str(pages), "limit": str(limit)})

    if ingest:
        client = TenderApiClient(api_base_url)
        source_record = client.ensure_source(
            name=source_name or connector.default_source_name,
            base_url=base_url or connector.default_base_url,
        )
        source_id = source_record["id"]
        source_name = source_record["name"]
        base_url = source_record["base_url"]

    context = FetchContext(
        source_id=source_id or f"{source}-source-id",
        source_name=source_name or connector.default_source_name,
        base_url=base_url or connector.default_base_url,
        user_agent="TenderBot/0.1 (+internal use)",
        metadata=metadata,
    )
    raw_items = await connector.fetch(context)
    normalized = [normalize_raw_tender(item) for item in raw_items]
    accepted, skip_reasons = filter_normalized_tenders(normalized)

    if ingest:
        saved = []
        for item in accepted:
            saved.append(client.ingest_tender(item))
        print(
            json.dumps(
                {
                    "fetched": len(normalized),
                    "ingested": len(saved),
                    "skipped": sum(skip_reasons.values()),
                    "skip_reasons": skip_reasons,
                    "source": context.source_name,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return

    print(
        json.dumps(
            {
                "items": accepted,
                "fetched": len(normalized),
                "skipped": sum(skip_reasons.values()),
                "skip_reasons": skip_reasons,
            },
            ensure_ascii=False,
            indent=2,
            default=json_default,
        )
    )


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Run tender collector connector")
    parser.add_argument("--source", default="mock", help="Connector name")
    parser.add_argument("--pages", type=int, default=1, help="List pages to fetch")
    parser.add_argument("--limit", type=int, default=20, help="Maximum notices to fetch")
    parser.add_argument("--ingest", action="store_true", help="Write results to backend API")
    parser.add_argument(
        "--api-base-url",
        default=os.environ.get("API_BASE_URL", "http://127.0.0.1:8020/api/v1"),
        help="Backend API base URL",
    )
    parser.add_argument("--source-id", default="", help="Override source id")
    parser.add_argument("--source-name", default="", help="Override source name")
    parser.add_argument("--base-url", default="", help="Override source base URL")
    parser.add_argument(
        "--categories",
        default="",
        help="Comma-separated CCGP paths, e.g. cggg/zygg/gkzb,cggg/dfgg/gkzb",
    )
    args = parser.parse_args()
    metadata = {}
    if args.categories:
        metadata["categories"] = args.categories
    asyncio.run(
        run(
            source=args.source,
            pages=args.pages,
            limit=args.limit,
            ingest=args.ingest,
            api_base_url=args.api_base_url,
            source_id=args.source_id,
            source_name=args.source_name,
            base_url=args.base_url,
            metadata=metadata,
        )
    )


if __name__ == "__main__":
    main()
