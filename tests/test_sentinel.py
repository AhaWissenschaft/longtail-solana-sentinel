"""Comprehensive unit & integration test suite for SyntraSentinel (100% offline/mocked, zero live flakiness)."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
from typing import Any

import pytest

from sentinel.coingecko_client import (
    COINGECKO_DEMO_ONCHAIN_BASE,
    COINGECKO_PRO_ONCHAIN_BASE,
    DEXSCREENER_API_BASE,
    GECKOTERMINAL_BASE,
    CoinGeckoSolanaClient,
    validate_solana_address,
)
from sentinel.mcp_server import MCP_TOOLS, handle_mcp_request
from sentinel.risk_engine import (
    compute_max_safe_trade_usd,
    estimate_price_impact_bps,
    evaluate_solana_pool,
    rank_longtail_scan,
)
from sentinel.server import make_handler
from sentinel.solana_actions import build_actions_json, build_audit_blink_get, build_audit_blink_post_message
import sentinel_cli

NOW = datetime(2026, 12, 11, 12, 0, 0, tzinfo=timezone.utc)

VALID_POOL_ADDR = "A6KHMiFzn9AM7VKBtVP4fZNY9bCo2jP63R9dphaW1vrq"
VALID_MINT_ADDR = "So11111111111111111111111111111111111111112"


def _sample_safe_pool() -> dict[str, Any]:
    return {
        "id": f"solana_{VALID_POOL_ADDR}",
        "attributes": {
            "address": VALID_POOL_ADDR,
            "name": "HEALTHY / SOL",
            "reserve_in_usd": "450000.0",
            "fdv_usd": "3200000.0",
            "market_cap_usd": "3200000.0",
            "base_token_price_usd": "0.145",
            "pool_created_at": "2026-10-01T00:00:00Z",
            "volume_usd": {"h24": "620000.0", "h1": "42000.0"},
            "price_change_percentage": {"m5": "0.8", "h1": "3.4", "h24": "11.2"},
            "transactions": {
                "h24": {"buys": 820, "sells": 760, "buyers": 410, "sellers": 390, "unique_traders": 640}
            },
        },
        "relationships": {
            "dex": {"data": {"id": "raydium"}},
            "base_token": {"data": {"id": f"solana_{VALID_MINT_ADDR}"}},
            "quote_token": {"data": {"id": f"solana_{VALID_MINT_ADDR}"}},
        },
    }


def _sample_honeypot_rug_pool() -> dict[str, Any]:
    return {
        "id": "solana_CDgonKs2JmAuxT2UPC19ULhe1tghKPBeQ5JyNaUUD7qb",
        "attributes": {
            "address": "CDgonKs2JmAuxT2UPC19ULhe1tghKPBeQ5JyNaUUD7qb",
            "name": "RUGTRAP / SOL",
            "reserve_in_usd": "2400.0",
            "fdv_usd": "950000.0",
            "pool_created_at": "2026-12-11T11:30:00Z",
            "volume_usd": {"h24": "85000.0", "h1": "85000.0"},
            "price_change_percentage": {"m5": "-42.0", "h1": "190.0", "h24": "410.0"},
            "transactions": {
                "h24": {"buys": 48, "sells": 0, "buyers": 12, "sellers": 0, "unique_traders": 12}
            },
        },
    }


def _sample_warn_pool() -> dict[str, Any]:
    return {
        "id": "solana_7qbRF6YsyGuLUVs6Y1q64bdVrfe4ZcUUz1JRdoVNUJnm",
        "attributes": {
            "address": "7qbRF6YsyGuLUVs6Y1q64bdVrfe4ZcUUz1JRdoVNUJnm",
            "name": "MIDCAP / USDC",
            "reserve_in_usd": "35000.0",
            "fdv_usd": "2100000.0",
            "pool_created_at": "2026-12-11T04:00:00Z",
            "volume_usd": {"h24": "48000.0", "h1": "3200.0"},
            "price_change_percentage": {"m5": "1.2", "h1": "6.5", "h24": "24.0"},
            "transactions": {
                "h24": {"buys": 95, "sells": 80, "buyers": 60, "sellers": 55, "unique_traders": 90}
            },
        },
    }


class FakeClient(CoinGeckoSolanaClient):
    def __init__(self) -> None:
        super().__init__(api_key="")

    def fetch_trending_pools(self, *, page: int = 1, limit: int = 20) -> list[dict[str, Any]]:
        return [_sample_honeypot_rug_pool(), _sample_warn_pool(), _sample_safe_pool()][:limit]

    def fetch_new_pools(self, *, page: int = 1, limit: int = 20) -> list[dict[str, Any]]:
        return [_sample_honeypot_rug_pool(), _sample_warn_pool()][:limit]

    def fetch_pool(self, pool_address: str) -> dict[str, Any]:
        addr = validate_solana_address(pool_address)
        if addr == VALID_POOL_ADDR:
            return _sample_safe_pool()
        return _sample_honeypot_rug_pool()

    def fetch_token_pools(self, token_mint: str, *, limit: int = 10) -> list[dict[str, Any]]:
        validate_solana_address(token_mint)
        return [_sample_safe_pool(), _sample_warn_pool()][:limit]


def test_validate_solana_address_blocks_ssrf_and_traversal() -> None:
    assert validate_solana_address(VALID_POOL_ADDR) == VALID_POOL_ADDR
    for bad in ["", "../etc/passwd", "http://169.254.169.254", "0x1234", "bad$addr!"]:
        with pytest.raises(ValueError):
            validate_solana_address(bad)


def test_client_tier_selection() -> None:
    c_pub = CoinGeckoSolanaClient(api_key="")
    assert c_pub.base_url == GECKOTERMINAL_BASE
    assert c_pub.source_label == "geckoterminal-public-v2"

    c_demo = CoinGeckoSolanaClient(api_key="demo" + "-unit", is_pro=False)
    assert c_demo.base_url == COINGECKO_DEMO_ONCHAIN_BASE
    assert "x-cg-demo-api-key" in c_demo._headers()

    c_pro = CoinGeckoSolanaClient(api_key="pro" + "-unit", is_pro=True)
    assert c_pro.base_url == COINGECKO_PRO_ONCHAIN_BASE
    assert "x-cg-pro-api-key" in c_pro._headers()


def test_amm_price_impact_and_max_safe_trade_math() -> None:
    # Reserve $200k => half reserve $100k; $1,000 trade => 1000 / 101000 ~= 99.01 bps
    bps = estimate_price_impact_bps(1000.0, 200_000.0)
    assert 98.5 <= bps <= 99.5
    assert estimate_price_impact_bps(100.0, 0.0) == 10000.0
    max_trade = compute_max_safe_trade_usd(200_000.0, max_impact_bps=100.0)
    assert abs(estimate_price_impact_bps(max_trade, 200_000.0) - 100.0) < 0.2


def test_risk_engine_verdicts_go_warn_block() -> None:
    safe = evaluate_solana_pool(_sample_safe_pool(), trade_usd=250.0, now_utc=NOW)
    assert safe["verdict"] == "GO"
    assert safe["risk_score"] == 0
    assert safe["flag_count"] == 0
    assert safe["max_safe_trade_usd"] > 2000.0

    warn = evaluate_solana_pool(_sample_warn_pool(), trade_usd=250.0, now_utc=NOW)
    assert warn["verdict"] == "WARN"
    assert 30 <= warn["risk_score"] < 60
    assert any(f["code"] == "LOW_LIQUIDITY" for f in warn["flags"])

    rug = evaluate_solana_pool(_sample_honeypot_rug_pool(), trade_usd=250.0, now_utc=NOW)
    assert rug["verdict"] == "BLOCK"
    assert rug["risk_score"] == 100
    assert rug["max_safe_trade_usd"] == 0.0
    codes = {f["code"] for f in rug["flags"]}
    assert "EXTREME_LOW_LIQUIDITY" in codes
    assert "CRITICAL_PRICE_IMPACT" in codes
    assert "HONEYPOT_ZERO_SELLS" in codes
    assert "WASH_TRADING_SIGNAL" in codes
    assert "ULTRA_FRESH_POOL" in codes


def test_rank_longtail_scan_orders_safest_first_and_supports_only_go() -> None:
    raw = [_sample_honeypot_rug_pool(), _sample_warn_pool(), _sample_safe_pool()]
    ranked = rank_longtail_scan(raw, trade_usd=250.0, only_go=False, now_utc=NOW)
    assert ranked["verdict_counts"] == {"GO": 1, "WARN": 1, "BLOCK": 1}
    assert [p["verdict"] for p in ranked["pools"]] == ["GO", "WARN", "BLOCK"]

    only_go = rank_longtail_scan(raw, trade_usd=250.0, only_go=True, now_utc=NOW)
    assert only_go["returned_count"] == 1
    assert only_go["pools"][0]["verdict"] == "GO"


def test_solana_actions_blink_builders() -> None:
    manifest = build_actions_json()
    assert "rules" in manifest and len(manifest["rules"]) >= 2

    safe = evaluate_solana_pool(_sample_safe_pool(), trade_usd=250.0, now_utc=NOW)
    blink = build_audit_blink_get("https://example.org", safe)
    assert blink["type"] == "action"
    assert "[GO" in blink["title"]
    assert len(blink["links"]["actions"]) == 2

    post_msg = build_audit_blink_post_message(safe, account=VALID_MINT_ADDR)
    assert post_msg["type"] == "message"
    assert "GO" in post_msg["message"]
    assert post_msg["account"] == VALID_MINT_ADDR


def test_mcp_server_initialize_list_and_tool_calls() -> None:
    client = FakeClient()
    init = handle_mcp_request({"jsonrpc": "2.0", "id": 1, "method": "initialize"}, client=client)
    assert init["result"]["serverInfo"]["name"] == "syntra-sentinel-solana"

    listed = handle_mcp_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, client=client)
    assert len(listed["result"]["tools"]) == len(MCP_TOOLS) == 3

    scan_resp = handle_mcp_request(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "scan_solana_longtail_pools", "arguments": {"mode": "trending", "limit": 3}},
        },
        client=client,
    )
    assert scan_resp["result"]["isError"] is False
    assert scan_resp["result"]["structuredContent"]["verdict_counts"]["GO"] == 1

    pool_resp = handle_mcp_request(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "audit_solana_pool_risk", "arguments": {"pool_address": VALID_POOL_ADDR, "trade_usd": 500}},
        },
        client=client,
    )
    assert pool_resp["result"]["structuredContent"]["verdict"] == "GO"


def test_http_server_routes_and_solana_actions_headers() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(FakeClient()))
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        base = f"http://127.0.0.1:{port}"
        with opener.open(f"{base}/api/health", timeout=5) as r:
            assert r.status == 200
            assert r.headers.get("X-Action-Version") == "2.2"
            assert json.loads(r.read())["ok"] is True

        with opener.open(f"{base}/actions.json", timeout=5) as r:
            assert r.status == 200
            assert "rules" in json.loads(r.read())

        with opener.open(f"{base}/api/scan?mode=trending&trade_usd=250", timeout=5) as r:
            data = json.loads(r.read())
            assert data["verdict_counts"]["BLOCK"] == 1

        with opener.open(f"{base}/api/actions/audit?pool={VALID_POOL_ADDR}", timeout=5) as r:
            blink = json.loads(r.read())
            assert blink["type"] == "action"

        post_req = urllib.request.Request(
            f"{base}/api/actions/audit?pool={VALID_POOL_ADDR}&trade_usd=250",
            data=json.dumps({"account": VALID_MINT_ADDR}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(post_req, timeout=5) as r:
            msg = json.loads(r.read())
            assert msg["type"] == "message"
            assert msg["preflight"]["verdict"] == "GO"

        with pytest.raises(urllib.error.HTTPError) as exc:
            opener.open(f"{base}/api/audit/pool/invalid..addr", timeout=5)
        assert exc.value.code == 400
    finally:
        server.shutdown()
        server.server_close()


def test_cli_scan_with_monkeypatched_client(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(sentinel_cli, "CoinGeckoSolanaClient", FakeClient)
    rc = sentinel_cli.main(["scan", "--mode", "trending", "--limit", "3", "--trade-usd", "250"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["verdict_counts"] == {"GO": 1, "WARN": 1, "BLOCK": 1}


def test_client_429_fallback_and_ttl_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    import io

    calls: list[str] = []
    client = CoinGeckoSolanaClient(api_key="", cache_ttl=60.0)

    def fake_fetch(url: str, headers: dict[str, str]) -> dict[str, Any]:
        calls.append(url)
        if url.startswith(GECKOTERMINAL_BASE):
            raise urllib.error.HTTPError(url, 429, "Rate Limit", {}, io.BytesIO(b"rate limit"))
        return {"data": [_sample_safe_pool()]}

    monkeypatch.setattr(client, "_fetch_url_json", fake_fetch)
    pools1 = client.fetch_trending_pools(limit=1)
    pools2 = client.fetch_trending_pools(limit=1)
    assert len(pools1) == 1
    assert len(pools2) == 1
    # First call tried GeckoTerminal (429) then fell back to CoinGecko Onchain; second call hit TTL cache.
    assert len(calls) == 2
    assert calls[0].startswith(GECKOTERMINAL_BASE)
    assert calls[1].startswith(COINGECKO_DEMO_ONCHAIN_BASE)
    assert client.source_label == "geckoterminal-public-v2"


def test_client_dexscreener_fallback_when_both_cg_endpoints_429(monkeypatch: pytest.MonkeyPatch) -> None:
    import io

    client = CoinGeckoSolanaClient(api_key="", cache_ttl=60.0)

    def fake_fetch(url: str, headers: dict[str, str]) -> Any:
        if url.startswith(GECKOTERMINAL_BASE) or url.startswith(COINGECKO_DEMO_ONCHAIN_BASE):
            raise urllib.error.HTTPError(url, 429, "Rate Limit", {}, io.BytesIO(b"rate limit"))
        if url == f"{DEXSCREENER_API_BASE}/token-boosts/top/v1":
            return [{"chainId": "solana", "tokenAddress": VALID_MINT_ADDR}]
        if url.startswith(f"{DEXSCREENER_API_BASE}/tokens/v1/solana/"):
            return [
                {
                    "chainId": "solana",
                    "dexId": "raydium",
                    "pairAddress": VALID_POOL_ADDR,
                    "baseToken": {"address": VALID_MINT_ADDR, "symbol": "WSOL"},
                    "quoteToken": {"address": VALID_MINT_ADDR, "symbol": "USDC"},
                    "priceUsd": "150.0",
                    "txns": {"h24": {"buys": 120, "sells": 110}},
                    "volume": {"h24": 500000.0, "h1": 45000.0},
                    "priceChange": {"m5": 0.4, "h1": 2.1, "h24": 5.5},
                    "liquidity": {"usd": 350000.0},
                    "fdv": 2500000.0,
                    "marketCap": 2500000.0,
                    "pairCreatedAt": 1700000000000,
                }
            ]
        raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(client, "_fetch_url_json", fake_fetch)
    pools = client.fetch_trending_pools(limit=5)
    assert len(pools) == 1
    assert client.source_label == "dexscreener-fallback-on-cg-429"
    ranked = rank_longtail_scan(pools, trade_usd=250.0, now_utc=NOW)
    assert ranked["returned_count"] == 1
    assert ranked["pools"][0]["verdict"] == "GO"
    assert ranked["pools"][0]["name"] == "WSOL / USDC"
