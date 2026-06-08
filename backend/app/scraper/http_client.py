"""Browser-impersonating HTTP client used by the scraper.

Canadian Tire's edge (Akamai Bot Manager) inspects the TLS / HTTP/2
fingerprint of every request, so a vanilla ``httpx`` client gets blocked
with 403 even when headers look correct.

``curl_cffi`` performs the TLS handshake with the exact ALPN + cipher
ordering + JA3 fingerprint of real Chrome, which lets us through.
"""

from __future__ import annotations

import asyncio
import random
from typing import Any
from urllib import robotparser
from urllib.parse import urlparse

from curl_cffi import requests as cffi_requests

from app.core.config import settings
from app.core.logging import get_logger

log = get_logger(__name__)


_ROBOTS_CACHE: robotparser.RobotFileParser | None = None
_ROBOTS_TRIED = False


def _load_robots() -> robotparser.RobotFileParser | None:
    """Load and cache canadiantire.ca/robots.txt for politeness checks.

    We fetch the file via ``curl_cffi`` (same TLS fingerprint as the rest of
    the scraper) so that Akamai doesn't block / hang the request the way it
    does with the urllib default fetcher.
    """

    global _ROBOTS_CACHE, _ROBOTS_TRIED
    if _ROBOTS_TRIED:
        return _ROBOTS_CACHE
    _ROBOTS_TRIED = True
    if not settings.scraper_respect_robots:
        return None
    try:
        resp = cffi_requests.get(
            settings.scraper_robots_url,
            impersonate="chrome131",
            timeout=10,
            headers={
                "User-Agent": settings.scraper_user_agent,
                "Accept": "text/plain, */*",
            },
        )
        if resp.status_code != 200:
            log.warning("robots_unavailable", status=resp.status_code)
            return None
        parser = robotparser.RobotFileParser()
        parser.parse(resp.text.splitlines())
        _ROBOTS_CACHE = parser
        log.info("robots_loaded", url=settings.scraper_robots_url, size=len(resp.text))
    except Exception as exc:
        log.warning("robots_load_failed", error=str(exc))
    return _ROBOTS_CACHE


def _robots_allows(url: str, user_agent: str) -> bool:
    """Return True if robots.txt permits ``url``. Defaults open on errors."""

    parser = _load_robots()
    if parser is None:
        return True
    try:
        path = urlparse(url).path or "/"
        return parser.can_fetch(user_agent, path)
    except Exception:
        return True


# Required Akamai-gated headers used by canadiantire.ca XHR calls.
DEFAULT_API_HEADERS: dict[str, str] = {
    "Ocp-Apim-Subscription-Key": "c01ef3612328420c9f5cd9277e815a0e",
    "baseSiteId": "CTR",
    "bannerid": "CTR",
    "service-client": "ctr/web",
    "x-web-host": "www.canadiantire.ca",
    "lang": "en_CA",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-CA,en;q=0.9",
    "Referer": "https://www.canadiantire.ca/",
    "service-version": "v1",
    "browse-mode": "OFF",
}


class ScraperHttpClient:
    """Thin async wrapper around ``curl_cffi`` with retries and politeness."""

    def __init__(
        self,
        base_url: str | None = None,
        proxy: str | None = None,
        timeout: float = 30.0,
        request_delay: float | None = None,
        impersonate: str = "chrome131",
    ) -> None:
        self.base_url = base_url or settings.scraper_base_url
        self.proxy = proxy or settings.scraper_proxy_url
        self.request_delay = (
            request_delay if request_delay is not None else settings.scraper_request_delay
        )
        self._timeout = timeout
        self._impersonate = impersonate
        self._session: cffi_requests.Session | None = None

    async def __aenter__(self) -> "ScraperHttpClient":
        self._session = cffi_requests.Session()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        if self._session is not None:
            self._session.close()

    async def get_json(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> dict | list | None:
        """GET ``path`` and decode the JSON body. Returns ``None`` on failure."""

        url = path if path.startswith("http") else f"{self.base_url}{path}"
        headers = {**DEFAULT_API_HEADERS}
        if extra_headers:
            headers.update(extra_headers)

        if not _robots_allows(url, settings.scraper_user_agent):
            log.warning("robots_disallow", url=url)
            return None

        last_exc: Exception | None = None
        for attempt in range(1, settings.scraper_max_retries + 1):
            await self._polite_delay()
            try:
                resp = await asyncio.to_thread(
                    self._session.get,
                    url,
                    params=params,
                    headers=headers,
                    impersonate=self._impersonate,
                    timeout=self._timeout,
                    proxies={"https": self.proxy, "http": self.proxy} if self.proxy else None,
                )
                if resp.status_code == 200:
                    try:
                        return resp.json()
                    except Exception as exc:
                        log.warning("json_decode_failed", url=url, error=str(exc))
                        return None
                if resp.status_code in (403, 429, 503):
                    log.warning(
                        "scraper_blocked",
                        url=url,
                        status=resp.status_code,
                        attempt=attempt,
                    )
                    await asyncio.sleep(2 ** attempt + random.random())
                    continue
                log.warning("scraper_non_200", url=url, status=resp.status_code)
                return None
            except Exception as exc:
                last_exc = exc
                log.warning("scraper_exception", url=url, attempt=attempt, error=str(exc))
                await asyncio.sleep(1.5 * attempt)

        if last_exc is not None:
            log.error("scraper_request_failed", url=url, error=str(last_exc))
        return None

    async def post_json(
        self,
        path: str,
        json_body: Any,
        params: dict[str, Any] | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> dict | list | None:
        """POST ``json_body`` to ``path`` and decode the JSON response.

        Same TLS impersonation / retry / politeness as :meth:`get_json`.
        Returns ``None`` on persistent failure.
        """

        url = path if path.startswith("http") else f"{self.base_url}{path}"
        headers = {**DEFAULT_API_HEADERS, "Content-Type": "application/json"}
        if extra_headers:
            headers.update(extra_headers)

        if not _robots_allows(url, settings.scraper_user_agent):
            log.warning("robots_disallow", url=url)
            return None

        last_exc: Exception | None = None
        for attempt in range(1, settings.scraper_max_retries + 1):
            await self._polite_delay()
            try:
                resp = await asyncio.to_thread(
                    self._session.post,
                    url,
                    params=params,
                    json=json_body,
                    headers=headers,
                    impersonate=self._impersonate,
                    timeout=self._timeout,
                    proxies={"https": self.proxy, "http": self.proxy} if self.proxy else None,
                )
                if resp.status_code == 200:
                    try:
                        return resp.json()
                    except Exception as exc:
                        log.warning("json_decode_failed", url=url, error=str(exc))
                        return None
                if resp.status_code in (403, 429, 503):
                    log.warning("scraper_blocked", url=url, status=resp.status_code, attempt=attempt)
                    await asyncio.sleep(2 ** attempt + random.random())
                    continue
                log.warning("scraper_non_200", url=url, status=resp.status_code)
                return None
            except Exception as exc:
                last_exc = exc
                log.warning("scraper_exception", url=url, attempt=attempt, error=str(exc))
                await asyncio.sleep(1.5 * attempt)

        if last_exc is not None:
            log.error("scraper_request_failed", url=url, error=str(last_exc))
        return None

    async def get_text(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> str | None:
        """GET ``path`` and return the raw text body (e.g. XML sitemaps).

        Same TLS impersonation / retry / politeness as :meth:`get_json`, but
        returns the undecoded response text instead of parsed JSON. Returns
        ``None`` on persistent failure.
        """

        url = path if path.startswith("http") else f"{self.base_url}{path}"
        headers = {
            "User-Agent": settings.scraper_user_agent,
            "Accept": "application/xml, text/xml, text/plain, */*",
            "Accept-Language": "en-CA,en;q=0.9",
        }
        if extra_headers:
            headers.update(extra_headers)

        if not _robots_allows(url, settings.scraper_user_agent):
            log.warning("robots_disallow", url=url)
            return None

        last_exc: Exception | None = None
        for attempt in range(1, settings.scraper_max_retries + 1):
            await self._polite_delay()
            try:
                resp = await asyncio.to_thread(
                    self._session.get,
                    url,
                    params=params,
                    headers=headers,
                    impersonate=self._impersonate,
                    timeout=self._timeout,
                    proxies={"https": self.proxy, "http": self.proxy} if self.proxy else None,
                )
                if resp.status_code == 200:
                    return resp.text
                if resp.status_code in (403, 429, 503):
                    log.warning("scraper_blocked", url=url, status=resp.status_code, attempt=attempt)
                    await asyncio.sleep(2 ** attempt + random.random())
                    continue
                log.warning("scraper_non_200", url=url, status=resp.status_code)
                return None
            except Exception as exc:
                last_exc = exc
                log.warning("scraper_exception", url=url, attempt=attempt, error=str(exc))
                await asyncio.sleep(1.5 * attempt)

        if last_exc is not None:
            log.error("scraper_request_failed", url=url, error=str(last_exc))
        return None

    async def _polite_delay(self) -> None:
        if self.request_delay > 0:
            jitter = random.uniform(0, self.request_delay / 2)
            await asyncio.sleep(self.request_delay + jitter)
