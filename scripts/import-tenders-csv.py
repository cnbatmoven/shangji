import argparse
import csv
import json
import os
import sys
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


DEFAULT_API_BASE_URL = os.environ.get("API_BASE_URL", "http://127.0.0.1:8020/api/v1")


def internal_api_token() -> str:
    return (
        os.environ.get("INTERNAL_API_TOKEN")
        or os.environ.get("API_TOKEN")
        or os.environ.get("SECURITY_ADMIN_API_KEY")
        or os.environ.get("SECURITY_OPERATOR_API_KEY")
        or ""
    ).strip()


def request(api_base_url: str, path: str, method: str = "GET", payload: Optional[Dict[str, Any]] = None) -> Any:
    data = None
    headers = {"Content-Type": "application/json"}
    token = internal_api_token()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = Request(f"{api_base_url.rstrip('/')}{path}", data=data, headers=headers, method=method)
    with urlopen(req, timeout=30) as response:
        if response.status == 204:
            return None
        return json.loads(response.read().decode("utf-8"))


def ensure_source(api_base_url: str, args: argparse.Namespace) -> Dict[str, Any]:
    sources = request(api_base_url, "/sources")
    for source in sources:
        if source["name"] == args.source_name:
            return source

    if args.dry_run:
        return {
            "id": "dry-run-source-id",
            "name": args.source_name,
            "source_type": args.source_type,
            "access_mode": args.access_mode,
            "access_config": access_config(args),
            "base_url": args.base_url,
        }

    return request(
        api_base_url,
        "/sources",
        "POST",
        {
            "name": args.source_name,
            "source_type": args.source_type,
            "access_mode": args.access_mode,
            "access_config": access_config(args),
            "base_url": args.base_url,
            "region": args.region,
            "industry": args.industry,
            "priority": args.priority,
            "status": "active",
            "auth_required": args.auth_required,
            "auth_basis": args.auth_basis,
            "owner": args.owner,
            "compliance_status": args.compliance_status,
            "crawl_interval_minutes": args.crawl_interval_minutes,
            "notes": args.notes,
        },
    )


def access_config(args: argparse.Namespace) -> Dict[str, Any]:
    return {
        "file_format": "csv",
        "template_path": str(args.file),
        "import_owner": args.owner,
        "import_channel": "local_script",
    }


def split_values(value: str) -> List[str]:
    return [item.strip() for item in (value or "").replace("，", ",").replace("；", ";").replace(",", ";").split(";") if item.strip()]


def parse_decimal(value: str) -> Optional[str]:
    if not value:
        return None
    normalized = value.replace(",", "").replace("￥", "").replace("¥", "").strip()
    if not normalized:
        return None
    try:
        return str(Decimal(normalized))
    except InvalidOperation:
        return None


def parse_datetime(value: str) -> Optional[str]:
    if not value:
        return None
    normalized = value.strip().replace("T", " ")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(normalized, fmt).isoformat()
        except ValueError:
            continue
    return value


def attachments_from_row(row: Dict[str, str]) -> List[Dict[str, Any]]:
    urls = split_values(row.get("attachment_urls", ""))
    names = split_values(row.get("attachment_names", ""))
    types = split_values(row.get("attachment_types", ""))
    attachments = []

    for index, url in enumerate(urls):
        file_name = names[index] if index < len(names) else url.rsplit("/", 1)[-1]
        file_type = types[index] if index < len(types) else None
        if not file_type and "." in file_name:
            file_type = file_name.rsplit(".", 1)[-1].split("?", 1)[0].lower()
        attachments.append({"source_url": url, "file_name": file_name, "file_type": file_type})

    return attachments


def build_tender_payload(row: Dict[str, str], source: Dict[str, Any]) -> Dict[str, Any]:
    title = row["title"].strip()
    source_url = row["source_url"].strip()
    publish_time = parse_datetime(row.get("publish_time", ""))

    payload = {
        "source_id": source["id"],
        "source_name": source["name"],
        "source_url": source_url,
        "title": title,
        "announcement_type": row.get("announcement_type", "").strip() or "商机需求",
        "procurement_method": row.get("procurement_method", "").strip() or None,
        "buyer_name": row.get("buyer_name", "").strip() or None,
        "agency_name": row.get("agency_name", "").strip() or None,
        "region_name": row.get("region_name", "").strip() or None,
        "industry_tags": split_values(row.get("industry_tags", "")),
        "keywords": split_values(row.get("keywords", "")),
        "budget_amount": parse_decimal(row.get("budget_amount", "")),
        "currency": row.get("currency", "").strip() or "CNY",
        "publish_time": publish_time,
        "bid_deadline": parse_datetime(row.get("bid_deadline", "")),
        "status": row.get("status", "").strip() or "unknown",
        "raw_content": row.get("raw_content", "").strip() or title,
        "normalized_text": row.get("normalized_text", "").strip() or row.get("raw_content", "").strip() or title,
        "attachments": attachments_from_row(row),
        "events": [
            {
                "event_type": "导入",
                "event_title": title,
                "event_time": publish_time,
                "source_url": source_url,
            }
        ],
    }
    return {key: value for key, value in payload.items() if value is not None}


def import_csv(args: argparse.Namespace) -> None:
    csv_path = Path(args.file)
    if not csv_path.exists():
        raise FileNotFoundError(csv_path)

    source = ensure_source(args.api_base_url, args)
    imported = 0
    skipped = 0

    with csv_path.open("r", encoding=args.encoding, newline="") as file:
        reader = csv.DictReader(file)
        for row_number, row in enumerate(reader, start=2):
            if not row.get("title") or not row.get("source_url"):
                skipped += 1
                print(f"skip row {row_number}: title/source_url required", file=sys.stderr)
                continue
            payload = build_tender_payload(row, source)
            if args.dry_run:
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                request(args.api_base_url, "/tenders", "POST", payload)
            imported += 1

    print(json.dumps({"imported": imported, "skipped": skipped, "source": source["name"]}, ensure_ascii=False, indent=2))


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Import commercial platform or partner portal tenders from CSV")
    parser.add_argument("--file", required=True, help="CSV file path")
    parser.add_argument("--source-name", required=True, help="Data source name")
    parser.add_argument(
        "--source-type",
        default="third_party",
        help="third_party, commercial_lead, partner_portal, media_account",
    )
    parser.add_argument(
        "--access-mode",
        default="file_import",
        choices=("public_web", "email_subscription", "file_import", "authorized_account"),
        help="How this source is accessed",
    )
    parser.add_argument("--base-url", required=True, help="Source platform or portal URL")
    parser.add_argument("--api-base-url", default=DEFAULT_API_BASE_URL)
    parser.add_argument("--region", default="")
    parser.add_argument("--industry", default="广告营销")
    parser.add_argument("--priority", type=int, default=2)
    parser.add_argument("--owner", default="业务运营")
    parser.add_argument("--auth-required", action="store_true")
    parser.add_argument("--auth-basis", default="授权导入/人工导入")
    parser.add_argument("--compliance-status", default="confirmed")
    parser.add_argument("--crawl-interval-minutes", type=int, default=240)
    parser.add_argument("--notes", default="CSV 导入来源")
    parser.add_argument("--encoding", default="utf-8-sig")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    import_csv(args)


if __name__ == "__main__":
    try:
        main()
    except (HTTPError, URLError, TimeoutError, FileNotFoundError) as exc:
        print(f"Import failed: {exc}", file=sys.stderr)
        sys.exit(1)
