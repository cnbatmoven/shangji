import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List
from urllib.parse import urlencode
from urllib.request import Request, urlopen


ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
VENV_PYTHON = BACKEND_DIR / ".venv" / "Scripts" / "python.exe"
if VENV_PYTHON.exists() and Path(sys.executable).resolve() != VENV_PYTHON.resolve():
    os.execv(str(VENV_PYTHON), [str(VENV_PYTHON), str(Path(__file__).resolve()), *sys.argv[1:]])
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.rendered_page import render_url_with_browser  # noqa: E402
from app.services.source_url_review_service import source_url_evidence, status_from_evidence  # noqa: E402
from app.services.source_url_validator import SourceUrlValidationError, validate_source_url  # noqa: E402


def internal_api_token() -> str:
    return (
        os.environ.get("INTERNAL_API_TOKEN")
        or os.environ.get("API_TOKEN")
        or os.environ.get("SECURITY_ADMIN_API_KEY")
        or os.environ.get("SECURITY_OPERATOR_API_KEY")
        or os.environ.get("SECURITY_REVIEWER_API_KEY")
        or ""
    )


def fetch_json(url: str, api_token: str = "") -> Dict[str, Any]:
    headers = {"Authorization": f"Bearer {api_token}"} if api_token else {}
    request = Request(url, headers=headers)
    with urlopen(request, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


def fetch_review_samples(
    api_base_url: str,
    limit: int,
    status: str,
    review_status: str,
    api_token: str = "",
) -> List[Dict[str, Any]]:
    query = {"limit": limit}
    if status:
        query["status"] = status
    if review_status:
        query["review_status"] = review_status
    url = f"{api_base_url.rstrip('/')}/maintenance/source-url-reviews?{urlencode(query)}"
    payload = fetch_json(url, api_token=api_token)
    return list(payload.get("items") or [])


def tender_from_review(review: Dict[str, Any]) -> SimpleNamespace:
    return SimpleNamespace(
        id=review.get("tender_id") or "",
        source_id=review.get("source_id") or "",
        source_name=review.get("source_name") or "",
        source_url=review.get("source_url") or "",
        title=review.get("tender_title") or "",
        normalized_text="",
        raw_content="",
    )


async def check_review(review: Dict[str, Any], render_js: bool) -> Dict[str, Any]:
    tender = tender_from_review(review)
    result: Dict[str, Any] = {
        "review_id": review.get("id"),
        "tender_id": review.get("tender_id"),
        "title": tender.title,
        "source_url": tender.source_url,
        "previous_status": review.get("status"),
    }
    try:
        http_page = await validate_source_url(tender.source_url, verify_tls=False)
        http_evidence = source_url_evidence(tender, http_page, http_page.final_url)
        http_status, http_reason = status_from_evidence(tender, http_evidence)
        result["http"] = {
            "status": http_status,
            "reason": http_reason,
            "final_url": http_evidence.get("final_url"),
            "title_match_score": http_evidence.get("title_match_score"),
            "content_length": http_evidence.get("content_length"),
        }
    except SourceUrlValidationError as exc:
        result["http"] = {"status": "invalid_source_url", "reason": str(exc)[:500]}

    if not render_js:
        return result

    try:
        rendered = await render_url_with_browser(tender.source_url)
        render_evidence = source_url_evidence(tender, rendered, rendered.final_url)
        render_status, render_reason = status_from_evidence(tender, render_evidence)
        result["render"] = {
            "status": render_status,
            "reason": render_reason,
            "final_url": render_evidence.get("final_url"),
            "page_title": render_evidence.get("page_title"),
            "title_match_score": render_evidence.get("title_match_score"),
            "content_length": render_evidence.get("content_length"),
        }
    except Exception as exc:
        result["render"] = {"status": "needs_render", "reason": str(exc)[:500]}
    return result


async def main() -> int:
    parser = argparse.ArgumentParser(description="Live browser-render smoke check for source URL review samples")
    parser.add_argument("--api-base-url", default="http://127.0.0.1:8010/api/v1")
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--status", default="needs_render")
    parser.add_argument("--review-status", default="pending")
    parser.add_argument("--api-token", default=internal_api_token())
    parser.add_argument("--no-render", action="store_true")
    parser.add_argument("--soft", action="store_true", help="Always exit 0 after printing evidence")
    args = parser.parse_args()

    samples = fetch_review_samples(
        args.api_base_url,
        max(args.limit, 1),
        args.status,
        args.review_status,
        api_token=args.api_token,
    )
    checks = [await check_review(item, render_js=not args.no_render) for item in samples]
    summary: Dict[str, int] = {"total": len(checks), "valid": 0, "needs_render": 0, "needs_review": 0, "invalid_source_url": 0}
    for item in checks:
        final_status = (item.get("render") or item.get("http") or {}).get("status", "needs_review")
        summary[final_status] = summary.get(final_status, 0) + 1

    print(json.dumps({"summary": summary, "items": checks}, ensure_ascii=False, indent=2))
    if args.soft:
        return 0
    return 0 if summary.get("valid", 0) == summary["total"] else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
