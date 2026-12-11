"""CoinGecko Onchain / GeckoTerminal Solana DEX data client.

Supports both CoinGecko Pro/Analyst API (when COINGECKO_API_KEY is configured)
and the public GeckoTerminal v2 Solana endpoint with zero required API keys.
"""

from __future__ import annotations

from datetime import datetime, timezone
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
DEXSCREENER_API_BASE = "https://api.dexscreener.com"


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
        self._cache: dict[str, tuple[float, Any, str | None]] = {}
        self._last_source_override: str | None = None

    @property
    def base_url(self) -> str:
        if self.api_key and self.is_pro:
            return COINGECKO_PRO_ONCHAIN_BASE
        if self.api_key:
            return COINGECKO_DEMO_ONCHAIN_BASE
        return GECKOTERMINAL_BASE

    @property
    def source_label(self) -> str:
        if self._last_source_override:
            return self._last_source_override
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

    def _fetch_url_json(self, url: str, headers: dict[str, str]) -> Any:
        req = urllib.request.Request(url, headers=headers, method="GET")
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
            return json.loads(raw)

    def _normalize_dexscreener_pair(self, pair: dict[str, Any]) -> dict[str, Any] | None:
        if not isinstance(pair, dict) or pair.get("chainId") != "solana":
            return None
        pair_addr = str(pair.get("pairAddress") or "").strip()
        if not SOLANA_ADDR_RE.fullmatch(pair_addr):
            return None
        base_tok = pair.get("baseToken") if isinstance(pair.get("baseToken"), dict) else {}
        quote_tok = pair.get("quoteToken") if isinstance(pair.get("quoteToken"), dict) else {}
        base_sym = str(base_tok.get("symbol") or base_tok.get("name") or "TOKEN")
        quote_sym = str(quote_tok.get("symbol") or quote_tok.get("name") or "SOL")
        base_addr = str(base_tok.get("address") or "")
        quote_addr = str(quote_tok.get("address") or "")
        dex_id = str(pair.get("dexId") or "solana-dex")
        liq = pair.get("liquidity") if isinstance(pair.get("liquidity"), dict) else {}
        vol = pair.get("volume") if isinstance(pair.get("volume"), dict) else {}
        pch = pair.get("priceChange") if isinstance(pair.get("priceChange"), dict) else {}
        tx_h24 = (pair.get("txns") or {}).get("h24") if isinstance(pair.get("txns"), dict) else {}
        if not isinstance(tx_h24, dict):
            tx_h24 = {}
        buys = int(tx_h24.get("buys") or 0)
        sells = int(tx_h24.get("sells") or 0)

        created_iso = None
        created_ms = pair.get("pairCreatedAt")
        if isinstance(created_ms, (int, float)) and created_ms > 0:
            created_iso = datetime.fromtimestamp(float(created_ms) / 1000.0, tz=timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            )

        return {
            "id": f"solana_{pair_addr}",
            "type": "pool",
            "attributes": {
                "address": pair_addr,
                "name": f"{base_sym} / {quote_sym}",
                "dex_id": dex_id,
                "reserve_in_usd": str(liq.get("usd") or 0),
                "fdv_usd": str(pair.get("fdv") or 0),
                "market_cap_usd": str(pair.get("marketCap") or pair.get("fdv") or 0),
                "base_token_price_usd": str(pair.get("priceUsd") or 0),
                "pool_created_at": created_iso,
                "volume_usd": {
                    "h24": str(vol.get("h24") or 0),
                    "h1": str(vol.get("h1") or 0),
                },
                "price_change_percentage": {
                    "m5": str(pch.get("m5") or 0),
                    "h1": str(pch.get("h1") or 0),
                    "h24": str(pch.get("h24") or 0),
                },
                "transactions": {
                    "h24": {
                        "buys": buys,
                        "sells": sells,
                        "buyers": buys,
                        "sellers": sells,
                        "unique_traders": buys + sells,
                    }
                },
            },
            "relationships": {
                "dex": {"data": {"id": dex_id}},
                "base_token": {"data": {"id": f"solana_{base_addr}"}},
                "quote_token": {"data": {"id": f"solana_{quote_addr}"}},
            },
        }

    def _dexscreener_headers(self) -> dict[str, str]:
        return {"Accept": "application/json", "User-Agent": "SyntraSentinel-LongTail/1.0"}

    def _fetch_dexscreener_scan_fallback(self, mode: str, limit: int) -> dict[str, Any]:
        ds_headers = self._dexscreener_headers()
        feed = "token-profiles/latest/v1" if mode == "new" else "token-boosts/top/v1"
        raw_pairs: list[dict[str, Any]] = []
        try:
            items = self._fetch_url_json(f"{DEXSCREENER_API_BASE}/{feed}", ds_headers)
            if isinstance(items, list):
                sol_tokens: list[str] = []
                for item in items:
                    if isinstance(item, dict) and item.get("chainId") == "solana":
                        tok = str(item.get("tokenAddress") or "").strip()
                        if SOLANA_ADDR_RE.fullmatch(tok) and tok not in sol_tokens:
                            sol_tokens.append(tok)
                    if len(sol_tokens) >= 25:
                        break
                if sol_tokens:
                    pairs = self._fetch_url_json(
                        f"{DEXSCREENER_API_BASE}/tokens/v1/solana/{','.join(sol_tokens)}", ds_headers
                    )
                    if isinstance(pairs, list):
                        raw_pairs.extend(pairs)
        except Exception:
            raw_pairs = []

        if not raw_pairs:
            search_res = self._fetch_url_json(f"{DEXSCREENER_API_BASE}/latest/dex/search?q=SOL", ds_headers)
            if isinstance(search_res, dict) and isinstance(search_res.get("pairs"), list):
                raw_pairs.extend(search_res["pairs"])

        if mode == "new":
            raw_pairs.sort(key=lambda p: float(p.get("pairCreatedAt") or 0) if isinstance(p, dict) else 0.0, reverse=True)

        normalized: list[dict[str, Any]] = []
        seen_addrs: set[str] = set()
        for pair in raw_pairs:
            norm = self._normalize_dexscreener_pair(pair)
            if norm is None:
                continue
            addr = norm["attributes"]["address"]
            if addr in seen_addrs:
                continue
            seen_addrs.add(addr)
            normalized.append(norm)
            if len(normalized) >= limit:
                break

        if not normalized:
            raise RuntimeError("DexScreener Solana fallback returned zero pools")
        return {"data": normalized}

    def _fetch_dexscreener_pool_fallback(self, pool_address: str) -> dict[str, Any]:
        payload = self._fetch_url_json(
            f"{DEXSCREENER_API_BASE}/latest/dex/pairs/solana/{pool_address}",
            self._dexscreener_headers(),
        )
        pairs = payload.get("pairs") if isinstance(payload, dict) else None
        if isinstance(pairs, list):
            for pair in pairs:
                norm = self._normalize_dexscreener_pair(pair)
                if norm is not None:
                    return {"data": norm}
        raise RuntimeError(f"Pool not found on Solana: {pool_address}")

    def _fetch_dexscreener_token_pools_fallback(self, token_mint: str, limit: int) -> dict[str, Any]:
        pairs = self._fetch_url_json(
            f"{DEXSCREENER_API_BASE}/tokens/v1/solana/{token_mint}",
            self._dexscreener_headers(),
        )
        normalized: list[dict[str, Any]] = []
        if isinstance(pairs, list):
            for pair in pairs:
                norm = self._normalize_dexscreener_pair(pair)
                if norm is not None:
                    normalized.append(norm)
                if len(normalized) >= limit:
                    break
        return {"data": normalized}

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
                    self._last_source_override = cached[2]
                    return cached[1]

        bases = [self.base_url]
        if not self.api_key and self.base_url == GECKOTERMINAL_BASE:
            bases.append(COINGECKO_DEMO_ONCHAIN_BASE)

        last_error: Exception | None = None
        should_fallback_dexscreener = False
        for idx, base in enumerate(bases):
            url = f"{base}/{rel_path}"
            headers = self._headers()
            if base == COINGECKO_DEMO_ONCHAIN_BASE and not self.api_key:
                headers["Accept"] = "application/json"
            try:
                payload = self._fetch_url_json(url, headers)
                self._last_source_override = None
                if self.cache_ttl > 0:
                    with self._cache_lock:
                        self._cache[cache_key] = (time.monotonic(), payload, None)
                return payload
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", "replace")[:200] if hasattr(exc, "read") else ""
                last_error = RuntimeError(f"CoinGecko/GeckoTerminal HTTP {exc.code}: {detail}")
                if exc.code in (429, 500, 502, 503, 504):
                    should_fallback_dexscreener = True
                    if idx + 1 < len(bases):
                        continue
                break
            except urllib.error.URLError as exc:
                last_error = RuntimeError(f"CoinGecko/GeckoTerminal network error: {exc.reason}")
                should_fallback_dexscreener = True
                if idx + 1 < len(bases):
                    continue
                break

        if self.cache_ttl > 0:
            with self._cache_lock:
                cached = self._cache.get(cache_key)
                if cached and (time.monotonic() - cached[0]) < self.stale_ttl:
                    self._last_source_override = cached[2]
                    return cached[1]

        if should_fallback_dexscreener:
            try:
                clean_path = path.strip("/")
                if clean_path == "trending_pools":
                    ds_payload = self._fetch_dexscreener_scan_fallback("trending", 20)
                elif clean_path == "new_pools":
                    ds_payload = self._fetch_dexscreener_scan_fallback("new", 20)
                elif clean_path.startswith("pools/"):
                    ds_payload = self._fetch_dexscreener_pool_fallback(clean_path.split("/", 1)[1])
                elif clean_path.startswith("tokens/") and clean_path.endswith("/pools"):
                    mint = clean_path.split("/")[1]
                    ds_payload = self._fetch_dexscreener_token_pools_fallback(mint, 20)
                else:
                    ds_payload = None
                if ds_payload is not None:
                    override = "dexscreener-fallback-on-cg-429"
                    self._last_source_override = override
                    if self.cache_ttl > 0:
                        with self._cache_lock:
                            self._cache[cache_key] = (time.monotonic(), ds_payload, override)
                    return ds_payload
            except Exception:
                pass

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
