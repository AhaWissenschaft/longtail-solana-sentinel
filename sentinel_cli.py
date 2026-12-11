"""CLI entrypoint for SyntraSentinel: Autonomous Long-Tail Solana Risk & Preflight Agent."""

from __future__ import annotations

import argparse
import json
import sys

from sentinel.coingecko_client import CoinGeckoSolanaClient
from sentinel.risk_engine import evaluate_solana_pool, rank_longtail_scan


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="sentinel_cli.py",
        description="SyntraSentinel — Deterministic CoinGecko Onchain Solana Long-Tail Risk Agent",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_scan = sub.add_parser("scan", help="Scan live trending or newly launched Solana pools")
    p_scan.add_argument("--mode", choices=["trending", "new"], default="trending")
    p_scan.add_argument("--limit", type=int, default=10)
    p_scan.add_argument("--trade-usd", type=float, default=250.0)
    p_scan.add_argument("--only-go", action="store_true")

    p_pool = sub.add_parser("audit-pool", help="Audit a specific Solana pool address")
    p_pool.add_argument("pool_address", help="Solana Base58 pool address")
    p_pool.add_argument("--trade-usd", type=float, default=250.0)

    p_tok = sub.add_parser("audit-token", help="Audit all active pools for a Solana SPL token mint")
    p_tok.add_argument("token_mint", help="Solana Base58 SPL token mint")
    p_tok.add_argument("--trade-usd", type=float, default=250.0)
    p_tok.add_argument("--limit", type=int, default=5)

    args = parser.parse_args(argv)
    client = CoinGeckoSolanaClient()

    try:
        if args.cmd == "scan":
            pools = client.fetch_new_pools(limit=args.limit) if args.mode == "new" else client.fetch_trending_pools(limit=args.limit)
            result = rank_longtail_scan(pools, trade_usd=args.trade_usd, only_go=args.only_go)
            result["mode"] = args.mode
            result["data_source"] = client.source_label
        elif args.cmd == "audit-pool":
            pool = client.fetch_pool(args.pool_address)
            result = evaluate_solana_pool(pool, trade_usd=args.trade_usd)
            result["data_source"] = client.source_label
        else:
            pools = client.fetch_token_pools(args.token_mint, limit=args.limit)
            result = rank_longtail_scan(pools, trade_usd=args.trade_usd)
            result["token_mint"] = args.token_mint
            result["data_source"] = client.source_label
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2), file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
