"""Small, dependency-free Notion API client.

Uses the current data-sources API (not the deprecated databases query endpoint).
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any


class NotionAPIError(RuntimeError):
    def __init__(self, status: int, message: str, code: str | None = None):
        super().__init__(f"Notion API {status}: {message}")
        self.status = status
        self.code = code


class NotionAPI:
    def __init__(self, token: str | None = None, version: str | None = None, timeout: int = 30):
        self.token = (token or os.getenv("NOTION_TOKEN", "")).strip()
        self.version = (version or os.getenv("NOTION_VERSION", "2026-03-11")).strip()
        self.timeout = timeout
        if not self.token:
            raise ValueError("NOTION_TOKEN is not configured")

    def request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        url = "https://api.notion.com/v1/" + path.lstrip("/")
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Notion-Version": self.version,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "Memory-Hub/1.0",
        }
        request = urllib.request.Request(url, data=body, headers=headers, method=method.upper())
        last_error: Exception | None = None

        for attempt in range(4):
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    raw = response.read().decode("utf-8")
                    return json.loads(raw) if raw else {}
            except urllib.error.HTTPError as exc:
                raw = exc.read().decode("utf-8", errors="replace")
                try:
                    detail = json.loads(raw)
                except json.JSONDecodeError:
                    detail = {"message": raw or exc.reason}
                if exc.code == 429 or exc.code in (500, 502, 503, 504, 529):
                    retry_after = exc.headers.get("Retry-After")
                    delay = float(retry_after) if retry_after else min(2 ** attempt, 8)
                    last_error = NotionAPIError(exc.code, detail.get("message", str(exc)), detail.get("code"))
                    if attempt < 3:
                        time.sleep(delay)
                        continue
                raise NotionAPIError(exc.code, detail.get("message", str(exc)), detail.get("code")) from exc
            except (urllib.error.URLError, TimeoutError) as exc:
                last_error = exc
                if attempt < 3:
                    time.sleep(min(2 ** attempt, 8))
                    continue
                raise RuntimeError(f"Could not reach Notion API: {exc}") from exc
        raise RuntimeError(f"Notion API request failed: {last_error}")

    def get_data_source(self, data_source_id: str) -> dict[str, Any]:
        return self.request("GET", f"data_sources/{data_source_id}")

    def get_page(self, page_id: str) -> dict[str, Any]:
        return self.request("GET", f"pages/{page_id}")

    def update_page(self, page_id: str, properties: dict[str, Any]) -> dict[str, Any]:
        return self.request("PATCH", f"pages/{page_id}", {"properties": properties})

    def query_all_pages(self, data_source_id: str, page_size: int = 100) -> list[dict[str, Any]]:
        pages: list[dict[str, Any]] = []
        cursor: str | None = None
        while True:
            payload: dict[str, Any] = {"page_size": max(1, min(page_size, 100))}
            if cursor:
                payload["start_cursor"] = cursor
            result = self.request("POST", f"data_sources/{data_source_id}/query", payload)
            pages.extend(result.get("results", []))
            if not result.get("has_more"):
                break
            cursor = result.get("next_cursor")
            if not cursor:
                break
        return pages


def page_id_from_url(url: str) -> str:
    tail = url.split("/p/")[-1].split("/")[-1].split("?")[0].replace("-", "")
    if len(tail) != 32 or any(ch not in "0123456789abcdefABCDEF" for ch in tail):
        raise ValueError(f"Not a valid Notion page URL: {url}")
    return tail
