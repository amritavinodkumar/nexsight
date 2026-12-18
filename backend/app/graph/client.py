"""Minimal, dependency-light Microsoft Graph client: auth header, paging (@odata.nextLink), delta
(@odata.deltaLink), throttling (429/503 + Retry-After) and transient-error retries."""
from __future__ import annotations
import time
from collections.abc import Callable, Iterator
import httpx
from ..core.config import get_settings


class GraphError(RuntimeError):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(f"Graph {status} {code}: {message}")
        self.status, self.code = status, code


class GraphClient:
    def __init__(self, token_provider: Callable[[], str], transport: httpx.BaseTransport | None = None,
                 base: str | None = None, max_retries: int = 5, sleep: Callable[[float], None] = time.sleep):
        self.base = (base or get_settings().ms_graph_base).rstrip("/")
        self._token = token_provider
        self._http = httpx.Client(transport=transport, timeout=30)
        self.max_retries = max_retries
        self.sleep = sleep
        self.calls = 0

    def _url(self, path_or_url: str) -> str:
        return path_or_url if path_or_url.startswith("http") else self.base + path_or_url

    def request(self, method: str, path: str, **kw) -> httpx.Response:
        for attempt in range(self.max_retries + 1):
            self.calls += 1
            try:
                r = self._http.request(method, self._url(path),
                                       headers={"Authorization": f"Bearer {self._token()}", **kw.pop("headers", {})}, **kw)
            except httpx.TransportError:
                if attempt == self.max_retries:
                    raise
                self.sleep(min(30, 2 ** attempt))
                continue
            if r.status_code in (429, 503, 504) and attempt < self.max_retries:
                self.sleep(float(r.headers.get("Retry-After", 2 ** attempt)))
                continue
            if r.status_code >= 400:
                try:
                    err = r.json().get("error", {})
                except ValueError:
                    err = {}
                raise GraphError(r.status_code, err.get("code", "error"), err.get("message", r.text[:300]))
            return r
        raise GraphError(429, "throttled", "retries exhausted")

    def get(self, path: str, **params) -> dict:
        return self.request("GET", path, params=params or None).json()

    def post(self, path: str, json: dict) -> dict:
        return self.request("POST", path, json=json).json()

    def patch(self, path: str, json: dict) -> dict:
        return self.request("PATCH", path, json=json).json()

    def delete(self, path: str) -> None:
        self.request("DELETE", path)

    def paged(self, path: str, **params) -> Iterator[dict]:
        page = self.get(path, **params)
        while True:
            yield from page.get("value", [])
            nxt = page.get("@odata.nextLink")
            if not nxt:
                return
            page = self.get(nxt)

    def delta(self, path_or_link: str, **params) -> tuple[list[dict], str | None]:
        """Follow nextLinks to the end of a delta round; returns (items, deltaLink)."""
        items: list[dict] = []
        page = self.get(path_or_link, **params) if not path_or_link.startswith("http") else self.get(path_or_link)
        while True:
            items.extend(page.get("value", []))
            if "@odata.nextLink" in page:
                page = self.get(page["@odata.nextLink"])
                continue
            return items, page.get("@odata.deltaLink")
