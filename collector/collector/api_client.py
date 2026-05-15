import os
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List

import requests


class TenderApiClient:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        self.session.trust_env = False
        token = internal_api_token()
        if token:
            self.session.headers.update({"Authorization": f"Bearer {token}"})

    def list_sources(self) -> List[Dict[str, Any]]:
        response = self.session.get(f"{self.base_url}/sources", timeout=20)
        response.raise_for_status()
        return response.json()

    def create_source(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        response = self.session.post(f"{self.base_url}/sources", json=payload, timeout=20)
        response.raise_for_status()
        return response.json()

    def ensure_source(
        self,
        name: str,
        base_url: str,
        source_type: str = "government",
        region: str = "全国",
        industry: str = "政府采购",
    ) -> Dict[str, Any]:
        for source in self.list_sources():
            if source["name"] == name:
                return source
        return self.create_source(
            {
                "name": name,
                "source_type": source_type,
                "access_mode": "public_web",
                "access_config": {},
                "base_url": base_url,
                "region": region,
                "industry": industry,
                "priority": 1,
                "status": "active",
                "auth_required": False,
                "auth_basis": "公开页面",
                "owner": "数据运营",
                "compliance_status": "confirmed",
                "crawl_interval_minutes": 120,
                "notes": "公开网站 connector 自动创建",
            }
        )

    def ingest_tender(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        response = self.session.post(f"{self.base_url}/tenders", json=self._json_safe(payload), timeout=30)
        response.raise_for_status()
        return response.json()

    def _json_safe(self, value: Any) -> Any:
        if isinstance(value, dict):
            return {key: self._json_safe(item) for key, item in value.items()}
        if isinstance(value, list):
            return [self._json_safe(item) for item in value]
        if isinstance(value, (datetime, date)):
            return value.isoformat()
        if isinstance(value, Decimal):
            return str(value)
        return value


def internal_api_token() -> str:
    return (
        os.environ.get("INTERNAL_API_TOKEN")
        or os.environ.get("API_TOKEN")
        or os.environ.get("SECURITY_ADMIN_API_KEY")
        or os.environ.get("SECURITY_OPERATOR_API_KEY")
        or ""
    ).strip()
