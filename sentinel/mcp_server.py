"""Stdio JSON-RPC 2.0 MCP server for SyntraSentinel (CoinGecko Solana Long-Tail Risk Agent)."""

from __future__ import annotations

import json
import sys
from typing import Any

from sentinel import __version__
from sentinel.coingecko_client import CoinGeckoSolanaClient
from sentinel.risk_engine import evaluate_solana_pool, rank_longtail_scan

MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "scan_solana_longtail_pools",
        "description": (
            "Scan live Solana trending or newly created long-tail DEX pools from CoinGecko Onchain / "
            "GeckoTerminal and return deterministic GO/WARN/BLOCK verdicts, risk flags, and max safe trade sizes."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": ["trending", "new"], "default": "trending"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 20, "default": 10},
                "trade_usd": {"type": "number", "minimum": 1, "maximum": 1000000, "default": 250},
                "only_go": {"type": "boolean", "default": False},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "audit_solana_pool_risk",
        "description": (
            "Run a deterministic pre-trade rug, honeypot, liquidity, and AMM price-impact preflight "
            "on a specific Solana DEX pool address using CoinGecko Onchain data."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "pool_address": {"type": "string", "description": "Solana Base58 pool address"},
                "trade_usd": {"type": "number", "minimum": 1, "maximum": 1000000, "default": 250},
            },
            "required": ["pool_address"],
            "additionalProperties": False,
        },
    },
    {
        "name": "audit_solana_token_mint",
        "description": (
            "Fetch all active Solana DEX pools for a given SPL token mint via CoinGecko Onchain and rank "
            "them by deterministic execution safety and liquidity depth."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "token_mint": {"type": "string", "description": "Solana SPL token Base58 mint address"},
                "trade_usd": {"type": "number", "minimum": 1, "maximum": 1000000, "default": 250},
                "limit": {"type": "integer", "minimum": 1, "maximum": 20, "default": 5},
            },
            "required": ["token_mint"],
            "additionalProperties": False,
        },
    },
]


def handle_mcp_request(
    request: dict[str, Any],
    *,
    client: CoinGeckoSolanaClient | None = None,
) -> dict[str, Any]:
    """Process a single JSON-RPC 2.0 MCP request and return the response dict."""
    req_id = request.get("id")
    method = str(request.get("method") or "")
    params = request.get("params") if isinstance(request.get("params"), dict) else {}
    cg = client or CoinGeckoSolanaClient()

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "serverInfo": {"name": "syntra-sentinel-solana", "version": __version__},
                "capabilities": {"tools": {}},
            },
        }

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": MCP_TOOLS}}

    if method == "tools/call":
        name = str(params.get("name") or "")
        args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        try:
            if name == "scan_solana_longtail_pools":
                mode = str(args.get("mode") or "trending").lower()
                limit = int(args.get("limit") or 10)
                trade_usd = float(args.get("trade_usd") or 250.0)
                only_go = bool(args.get("only_go", False))
                pools = cg.fetch_new_pools(limit=limit) if mode == "new" else cg.fetch_trending_pools(limit=limit)
                out = rank_longtail_scan(pools, trade_usd=trade_usd, only_go=only_go)
                out["mode"] = mode
                out["data_source"] = cg.source_label
            elif name == "audit_solana_pool_risk":
                pool_address = str(args.get("pool_address") or "")
                trade_usd = float(args.get("trade_usd") or 250.0)
                pool = cg.fetch_pool(pool_address)
                out = evaluate_solana_pool(pool, trade_usd=trade_usd)
                out["data_source"] = cg.source_label
            elif name == "audit_solana_token_mint":
                token_mint = str(args.get("token_mint") or "")
                trade_usd = float(args.get("trade_usd") or 250.0)
                limit = int(args.get("limit") or 5)
                pools = cg.fetch_token_pools(token_mint, limit=limit)
                out = rank_longtail_scan(pools, trade_usd=trade_usd)
                out["token_mint"] = token_mint
                out["data_source"] = cg.source_label
            else:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Unknown tool: {name}"},
                }
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(out, indent=2)}],
                    "structuredContent": out,
                    "isError": False,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps({"ok": False, "error": str(exc)})}],
                    "isError": True,
                },
            }

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Unsupported method: {method}"},
    }


def main() -> int:
    client = CoinGeckoSolanaClient()
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}
        else:
            if req.get("id") is None and req.get("method") == "notifications/initialized":
                continue
            resp = handle_mcp_request(req, client=client)
        sys.stdout.write(json.dumps(resp) + "\n")
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
