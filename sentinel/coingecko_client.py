"""CoinGecko Onchain / GeckoTerminal Solana DEX data client.

Supports both CoinGecko Pro/Analyst API (when COINGECKO_API_KEY is configured)
and the public GeckoTerminal v2 Solana endpoint with zero required API keys.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

SOLANA_ADDR_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")

GECKOTERMINAL_BASE = "https://api.geckoterminal.com/api/v2/networks/solana"
COINGECKO_PRO_ONCHAIN_BASE = "https://pro-api.coingecko.com/api/v3/onchain/networks/solana"
COINGECKO_DEMO_ONCHAIN_BASE = "https://api.coingecko.com/api/v3/onchain/networks/solana"


def validate_solana_address(address: str) -> str:
    """Validate a Solana Base58 mint or pool address to prevent path/SSRF injection."""
    cleaned = str(address or "").strip()
    if not SOLANA_ADDR_RE.fullmatch(cleaned):
        raise ValueError(f"Invalid Solana Base58 address: {cleaned[:48]!r}")
    return cleaned


class CoinGeckoSolanaClient:
    """Read-only HTTP client for CoinGecko Onchain & GeckoTerminal Solana endpoints."""

    def __init__(
        self,
        api_key: str | None = None,
        *,
        is_pro: bool = False,
        timeout: float = 15.0,
        cache_ttl: float = 45.0,
        stale_ttl: float = 900.0,
    ) -> None:
        self.api_key = (api_key if api_key is not None else os.environ.get("COINGECKO_API_KEY", "")).strip()
        self.is_pro = is_pro or os.environ.get("COINGECKO_API_TIER", "").lower() in ("pro", "analyst")
        self.timeout = float(timeout)
        self.cache_ttl = max(0.0, float(cache_ttl))
        self.stale_ttl = max(self.cache_ttl, float(stale_ttl))
        self._cache_lock = threading.Lock()
        self._cache: dict[str, tuple[float, dict[str, Any]]] = {}

    @property
    def base_url(self) -> str:
        if self.api_key and self.is_pro:
            return COINGECKO_PRO_ONCHAIN_BASE
        if self.api_key:
            return COINGECKO_DEMO_ONCHAIN_BASE
        return GECKOTERMINAL_BASE

    @property
    def source_label(self) -> str:
        if self.api_key and self.is_pro:
            return "coingecko-pro-onchain"
        if self.api_key:
            return "coingecko-demo-onchain"
        return "geckoterminal-public-v2"

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/json;version=20230302",
            "User-Agent": "SyntraSentinel-LongTail/1.0",
        }
        if self.api_key:
            key_header = "x-cg-pro-api-key" if self.is_pro else "x-cg-demo-api-key"
            headers[key_header] = self.api_key
        return headers

    def _fetch_url_json(self, url: str, headers: dict[str, str]) -> dict[str, Any]:
        req = urllib.request.Request(url, headers=headers, method="GET")
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
            return json.loads(raw)

    def _get_json(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        qs = ""
        if params:
            filtered = {k: v for k, v in params.items() if v is not None}
            if filtered:
                qs = "?" + urllib.parse.urlencode(filtered)
        rel_path = f"{path.lstrip('/')}{qs}"
        cache_key = f"{self.base_url}/{rel_path}"
        now = time.monotonic()

        if self.cache_ttl > 0:
            with self._cache_lock:
                cached = self._cache.get(cache_key)
                if cached and (now - cached[0]) < self.cache_ttl:
                    return cached[1]

        bases = [self.base_url]
        if not self.api_key and self.base_url == GECKOTERMINAL_BASE:
            bases.append(COINGECKO_DEMO_ONCHAIN_BASE)

        last_error: Exception | None = None
        for idx, base in enumerate(bases):
            url = f"{base}/{rel_path}"
            headers = self._headers()
            if base == COINGECKO_DEMO_ONCHAIN_BASE and not self.api_key:
                headers["Accept"] = "application/json"
            try:
                payload = self._fetch_url_json(url, headers)
                if self.cache_ttl > 0:
                    with self._cache_lock:
                        self._cache[cache_key] = (time.monotonic(), payload)
                return payload
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", "replace")[:200] if hasattr(exc, "read") else ""
                last_error = RuntimeError(f"CoinGecko/GeckoTerminal HTTP {exc.code}: {detail}")
                if exc.code in (429, 500, 502, 503, 504) and idx + 1 < len(bases):
                    continue
                break
            except urllib.error.URLError as exc:
                last_error = RuntimeError(f"CoinGecko/GeckoTerminal network error: {exc.reason}")
                if idx + 1 < len(bases):
                    continue
                break

        if self.cache_ttl > 0:
            with self._cache_lock:
                cached = self._cache.get(cache_key)
                if cached and (time.monotonic() - cached[0]) < self.stale_ttl:
                    return cached[1]

        assert last_error is not None
        raise last_error

    def fetch_trending_pools(self, *, page: int = 1, limit: int = 20) -> list[dict[str, Any]]:
        page = max(1, min(int(page), 10))
        limit = max(1, min(int(limit), 20))
        payload = self._get_json("trending_pools", {"page": page})
        return list(payload.get("data") or [])[:limit]

    def fetch_new_pools(self, *, page: int = 1, limit: int = 20) -> list[dict[str, Any]]:
        page = max(1, min(int(page), 10))
        limit = max(1, min(int(limit), 20))
        payload = self._get_json("new_pools", {"page": page})
        return list(payload.get("data") or [])[:limit]

    def fetch_pool(self, pool_address: str) -> dict[str, Any]:
        addr = validate_solana_address(pool_address)
        payload = self._get_json(f"pools/{addr}")
        data = payload.get("data")
        if not isinstance(data, dict):
            raise RuntimeError(f"Pool not found on Solana: {addr}")
        return data

    def fetch_token_pools(self, token_mint: str, *, limit: int = 10) -> list[dict[str, Any]]:
        mint = validate_solana_address(token_mint)
        limit = max(1, min(int(limit), 20))
        payload = self._get_json(f"tokens/{mint}/pools", {"page": 1})
        return list(payload.get("data") or [])[:limit]
