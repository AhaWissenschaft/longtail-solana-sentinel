"""Solana Actions / Blinks v2.2 metadata and read-only preflight response builders."""

from __future__ import annotations

import urllib.parse
from typing import Any

SOLANA_MAINNET_CAIP2 = "solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp"

ACTIONS_CORS_HEADERS: dict[str, str] = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, POST, PUT, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type, Authorization, Content-Encoding, Accept-Encoding, X-Accept-Action-Version, X-Accept-Blockchain-Ids",
    "Access-Control-Expose-Headers": "X-Action-Version, X-Blockchain-Ids",
    "X-Action-Version": "2.2",
    "X-Blockchain-Ids": SOLANA_MAINNET_CAIP2,
}


def build_actions_json() -> dict[str, Any]:
    """Return standard Solana Actions discovery manifest (/actions.json)."""
    return {
        "rules": [
            {"pathPattern": "/api/actions/**", "apiPath": "/api/actions/**"},
            {"pathPattern": "/audit/*", "apiPath": "/api/actions/audit?pool=*"},
        ]
    }


def build_audit_blink_get(
    base_url: str,
    report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a Solana Action (Blink) GET payload for deterministic pool risk preflight."""
    base = base_url.rstrip("/")
    icon_url = f"{base}/static/sentinel-icon.svg"
    if report:
        verdict = report["verdict"]
        score = report["risk_score"]
        name = report["name"]
        pool = report["pool_address"]
        reserve = report["metrics"]["reserve_usd"]
        max_safe = report["max_safe_trade_usd"]
        title = f"[{verdict} · Risk {score}/100] {name}"
        description = (
            f"CoinGecko Onchain deterministic preflight for Solana pool {pool[:6]}..{pool[-4:]}. "
            f"Reserve: ${reserve:,.0f} | Max safe trade (<=1% impact): ${max_safe:,.0f} | "
            f"Action: {report['agent_action_recommendation']}."
        )
        href_base = f"{base}/api/actions/audit?pool={urllib.parse.quote(pool)}"
    else:
        title = "SyntraSentinel: Solana Long-Tail Pool Risk Preflight"
        description = (
            "Run a deterministic, zero-LLM CoinGecko Onchain rug, honeypot, and slippage preflight "
            "check before executing any long-tail Solana swap."
        )
        href_base = f"{base}/api/actions/audit"

    return {
        "type": "action",
        "icon": icon_url,
        "title": title,
        "description": description,
        "label": "Run Risk Preflight",
        "links": {
            "actions": [
                {
                    "type": "post",
                    "label": "Simulate $250 Preflight",
                    "href": f"{href_base}{'&' if '?' in href_base else '?'}trade_usd=250",
                },
                {
                    "type": "post",
                    "label": "Custom Trade Preflight",
                    "href": f"{href_base}{'&' if '?' in href_base else '?'}pool={{pool}}&trade_usd={{trade_usd}}",
                    "parameters": [
                        {
                            "name": "pool",
                            "label": "Solana Pool Address (Base58)",
                            "required": report is None,
                        },
                        {
                            "name": "trade_usd",
                            "label": "Trade Size (USD)",
                            "required": True,
                        },
                    ],
                },
            ]
        },
    }


def build_audit_blink_post_message(report: dict[str, Any], account: str | None = None) -> dict[str, Any]:
    """Return a non-custodial Action 'message' response (zero wallet drain / zero private keys)."""
    flags_txt = ", ".join(f["code"] for f in report.get("flags", [])) or "NONE"
    return {
        "type": "message",
        "message": (
            f"SyntraSentinel Preflight [{report['verdict']}] for {report['name']}: "
            f"Risk {report['risk_score']}/100 | Impact {report['estimated_price_impact_bps']} bps | "
            f"Max Safe Trade ${report['max_safe_trade_usd']:,.2f} | Flags: {flags_txt}."
        ),
        "preflight": report,
        "account": account or "",
    }
