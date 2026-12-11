"""Deterministic zero-LLM risk & execution preflight engine for long-tail Solana pools.

Evaluates CoinGecko Onchain / GeckoTerminal pool snapshots and computes:
- Exact constant-product AMM price impact estimate (bps) for a candidate trade size
- Liquidity depth, FDV/liquidity stretch, wash-trading ratio, buy/sell honeypot skew,
  pool freshness (rug window), and extreme volatility signals
- Deterministic GO / WARN / BLOCK verdict + max safe trade size (USD)
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any


def _to_float(val: Any, default: float = 0.0) -> float:
    if val is None or val == "":
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _to_int(val: Any, default: int = 0) -> int:
    if val is None or val == "":
        return default
    try:
        return int(float(val))
    except (TypeError, ValueError):
        return default


def _parse_iso_utc(raw: Any) -> datetime | None:
    if not raw or not isinstance(raw, str):
        return None
    s = raw.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def estimate_price_impact_bps(trade_usd: float, reserve_usd: float) -> float:
    """Estimate constant-product AMM price impact in basis points.

    In a 50/50 constant-product pool with total TVL `reserve_usd`, one side holds
    `reserve_usd / 2`. A swap of `trade_usd` incurs approx `trade / (side + trade)`
    price impact before fees.
    """
    if trade_usd <= 0:
        return 0.0
    if reserve_usd <= 0:
        return 10000.0
    half_reserve = reserve_usd / 2.0
    impact = trade_usd / (half_reserve + trade_usd)
    return round(min(10000.0, impact * 10000.0), 2)


def compute_max_safe_trade_usd(reserve_usd: float, max_impact_bps: float = 100.0) -> float:
    """Return max USD swap size keeping AMM price impact <= max_impact_bps (default 1.0%)."""
    if reserve_usd <= 0 or max_impact_bps <= 0 or max_impact_bps >= 10000:
        return 0.0
    r = max_impact_bps / 10000.0
    half_reserve = reserve_usd / 2.0
    # trade / (half_reserve + trade) = r  =>  trade = half_reserve * r / (1 - r)
    return round(half_reserve * (r / (1.0 - r)), 2)


@dataclass
class RiskFlag:
    code: str
    severity: str  # CRITICAL | HIGH | MEDIUM | LOW
    penalty: int
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "penalty": self.penalty,
            "detail": self.detail,
        }


def evaluate_solana_pool(
    pool_obj: dict[str, Any],
    *,
    trade_usd: float = 250.0,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Deterministically evaluate a CoinGecko/GeckoTerminal Solana pool object."""
    if not isinstance(pool_obj, dict):
        raise ValueError("pool_obj must be a dict")
    trade_usd = max(0.0, float(trade_usd))
    now = now_utc or datetime.now(timezone.utc)

    attrs = pool_obj.get("attributes") if isinstance(pool_obj.get("attributes"), dict) else pool_obj
    rels = pool_obj.get("relationships") if isinstance(pool_obj.get("relationships"), dict) else {}

    pool_address = str(attrs.get("address") or pool_obj.get("id") or "").replace("solana_", "")
    name = str(attrs.get("name") or "UNKNOWN / UNKNOWN")
    dex_id = str((((rels.get("dex") or {}).get("data") or {}).get("id")) or attrs.get("dex_id") or "solana-dex")
    base_token_id = str((((rels.get("base_token") or {}).get("data") or {}).get("id")) or "").replace("solana_", "")
    quote_token_id = str((((rels.get("quote_token") or {}).get("data") or {}).get("id")) or "").replace("solana_", "")

    reserve_usd = _to_float(attrs.get("reserve_in_usd"))
    fdv_usd = _to_float(attrs.get("fdv_usd"))
    mcap_usd = _to_float(attrs.get("market_cap_usd"))
    base_price_usd = _to_float(attrs.get("base_token_price_usd"))

    vol = attrs.get("volume_usd") if isinstance(attrs.get("volume_usd"), dict) else {}
    vol_h24 = _to_float(vol.get("h24"))
    vol_h1 = _to_float(vol.get("h1"))

    pch = attrs.get("price_change_percentage") if isinstance(attrs.get("price_change_percentage"), dict) else {}
    chg_h24 = _to_float(pch.get("h24"))
    chg_h1 = _to_float(pch.get("h1"))
    chg_m5 = _to_float(pch.get("m5"))

    txns = attrs.get("transactions") if isinstance(attrs.get("transactions"), dict) else {}
    tx_h24 = txns.get("h24") if isinstance(txns.get("h24"), dict) else {}
    buys_24h = _to_int(tx_h24.get("buys"))
    sells_24h = _to_int(tx_h24.get("sells"))
    buyers_24h = _to_int(tx_h24.get("buyers"))
    sellers_24h = _to_int(tx_h24.get("sellers"))
    unique_traders_24h = _to_int(tx_h24.get("unique_traders"), max(buyers_24h, sellers_24h))

    created_dt = _parse_iso_utc(attrs.get("pool_created_at"))
    pool_age_hours: float | None = None
    if created_dt is not None:
        pool_age_hours = round(max(0.0, (now - created_dt).total_seconds() / 3600.0), 2)

    impact_bps = estimate_price_impact_bps(trade_usd, reserve_usd)
    flags: list[RiskFlag] = []

    # 1. Liquidity depth checks
    if reserve_usd < 10_000.0:
        flags.append(
            RiskFlag(
                code="EXTREME_LOW_LIQUIDITY",
                severity="CRITICAL",
                penalty=45,
                detail=f"Pool reserve ${reserve_usd:,.2f} is below $10,000 minimum safety floor.",
            )
        )
    elif reserve_usd < 50_000.0:
        flags.append(
            RiskFlag(
                code="LOW_LIQUIDITY",
                severity="HIGH",
                penalty=20,
                detail=f"Pool reserve ${reserve_usd:,.2f} is shallow (< $50,000); high rug/slippage exposure.",
            )
        )

    # 2. Trade price impact check
    if impact_bps >= 500.0:
        flags.append(
            RiskFlag(
                code="CRITICAL_PRICE_IMPACT",
                severity="CRITICAL",
                penalty=35,
                detail=f"Estimated AMM price impact {impact_bps:.1f} bps (>= 5.0%) for ${trade_usd:,.2f} swap.",
            )
        )
    elif impact_bps >= 200.0:
        flags.append(
            RiskFlag(
                code="HIGH_PRICE_IMPACT",
                severity="HIGH",
                penalty=15,
                detail=f"Estimated AMM price impact {impact_bps:.1f} bps (>= 2.0%) for ${trade_usd:,.2f} swap.",
            )
        )

    # 3. Honeypot / sell-lock asymmetry check
    if buys_24h >= 15 and sells_24h == 0:
        flags.append(
            RiskFlag(
                code="HONEYPOT_ZERO_SELLS",
                severity="CRITICAL",
                penalty=55,
                detail=f"24h transactions show {buys_24h} buys and 0 sells — potential sell-lock/honeypot.",
            )
        )
    elif buys_24h >= 25 and sells_24h > 0 and (buys_24h / sells_24h) >= 8.0:
        flags.append(
            RiskFlag(
                code="EXTREME_BUY_SELL_SKEW",
                severity="HIGH",
                penalty=25,
                detail=f"Severe buy/sell asymmetry ({buys_24h} buys vs {sells_24h} sells in 24h).",
            )
        )

    # 4. FDV-to-liquidity ratio (thin float / inflated valuation trap)
    fdv_to_liq = round(fdv_usd / reserve_usd, 2) if (fdv_usd > 0 and reserve_usd > 0) else None
    if fdv_to_liq is not None:
        if fdv_to_liq >= 150.0:
            flags.append(
                RiskFlag(
                    code="EXTREME_FDV_LIQUIDITY_RATIO",
                    severity="HIGH",
                    penalty=25,
                    detail=f"FDV/Liquidity ratio is {fdv_to_liq:.1f}x (FDV ${fdv_usd:,.0f} vs reserve ${reserve_usd:,.0f}).",
                )
            )
        elif fdv_to_liq >= 40.0:
            flags.append(
                RiskFlag(
                    code="ELEVATED_FDV_LIQUIDITY_RATIO",
                    severity="MEDIUM",
                    penalty=12,
                    detail=f"FDV/Liquidity ratio is {fdv_to_liq:.1f}x (>= 40x thin-liquidity warning).",
                )
            )

    # 5. Wash trading / low unique trader concentration
    vol_to_liq = round(vol_h24 / reserve_usd, 2) if (vol_h24 > 0 and reserve_usd > 0) else 0.0
    if vol_to_liq >= 25.0 and unique_traders_24h < 40:
        flags.append(
            RiskFlag(
                code="WASH_TRADING_SIGNAL",
                severity="HIGH",
                penalty=25,
                detail=f"24h volume/liquidity is {vol_to_liq:.1f}x with only {unique_traders_24h} unique traders.",
            )
        )

    # 6. Pool freshness (ultra-new launch rug window)
    if pool_age_hours is not None:
        if pool_age_hours < 2.0:
            flags.append(
                RiskFlag(
                    code="ULTRA_FRESH_POOL",
                    severity="HIGH",
                    penalty=22,
                    detail=f"Pool created {pool_age_hours:.2f}h ago (< 2h peak rug-pull window).",
                )
            )
        elif pool_age_hours < 24.0:
            flags.append(
                RiskFlag(
                    code="NEW_POOL_24H",
                    severity="MEDIUM",
                    penalty=10,
                    detail=f"Pool age is {pool_age_hours:.1f}h (< 24h early-discovery risk).",
                )
            )

    # 7. Extreme short-term volatility / dump check
    if abs(chg_h1) >= 80.0 or abs(chg_h24) >= 300.0 or chg_m5 <= -35.0:
        flags.append(
            RiskFlag(
                code="EXTREME_VOLATILITY",
                severity="MEDIUM",
                penalty=15,
                detail=f"Extreme price swing detected (5m: {chg_m5:+.1f}%, 1h: {chg_h1:+.1f}%, 24h: {chg_h24:+.1f}%).",
            )
        )

    # 8. Dead / stale pool check
    if vol_h24 < 500.0 and (buys_24h + sells_24h) < 5:
        flags.append(
            RiskFlag(
                code="STALE_POOL_ACTIVITY",
                severity="MEDIUM",
                penalty=15,
                detail=f"Very low 24h activity (${vol_h24:,.2f} volume, {buys_24h + sells_24h} txns).",
            )
        )

    risk_score = min(100, sum(f.penalty for f in flags))
    has_critical = any(f.severity == "CRITICAL" for f in flags)

    if has_critical or risk_score >= 60:
        verdict = "BLOCK"
        recommendation = "ABORT_PREFLIGHT"
        max_safe_trade = 0.0
    elif risk_score >= 30:
        verdict = "WARN"
        recommendation = "REDUCE_SIZE_OR_WAIT"
        max_safe_trade = compute_max_safe_trade_usd(reserve_usd, max_impact_bps=50.0)
    else:
        verdict = "GO"
        recommendation = "EXECUTE_WITH_SLIPPAGE_CAP"
        max_safe_trade = compute_max_safe_trade_usd(reserve_usd, max_impact_bps=100.0)

    return {
        "pool_address": pool_address,
        "name": name,
        "dex": dex_id,
        "base_token": base_token_id,
        "quote_token": quote_token_id,
        "verdict": verdict,
        "risk_score": risk_score,
        "agent_action_recommendation": recommendation,
        "requested_trade_usd": round(trade_usd, 2),
        "estimated_price_impact_bps": impact_bps,
        "max_safe_trade_usd": max_safe_trade,
        "metrics": {
            "reserve_usd": round(reserve_usd, 2),
            "fdv_usd": round(fdv_usd, 2),
            "market_cap_usd": round(mcap_usd, 2),
            "base_token_price_usd": base_price_usd,
            "volume_24h_usd": round(vol_h24, 2),
            "volume_1h_usd": round(vol_h1, 2),
            "fdv_to_liquidity_ratio": fdv_to_liq,
            "volume_to_liquidity_24h": vol_to_liq,
            "price_change_pct": {"m5": chg_m5, "h1": chg_h1, "h24": chg_h24},
            "txns_24h": {
                "buys": buys_24h,
                "sells": sells_24h,
                "buyers": buyers_24h,
                "sellers": sellers_24h,
                "unique_traders": unique_traders_24h,
            },
            "pool_age_hours": pool_age_hours,
        },
        "flags": [f.to_dict() for f in flags],
        "flag_count": len(flags),
        "deterministic": True,
        "is_financial_advice": False,
    }


def rank_longtail_scan(
    pools: list[dict[str, Any]],
    *,
    trade_usd: float = 250.0,
    only_go: bool = False,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Evaluate and rank a batch of CoinGecko Solana pools (safest + most liquid first)."""
    evaluated = [evaluate_solana_pool(p, trade_usd=trade_usd, now_utc=now_utc) for p in pools]
    counts = {"GO": 0, "WARN": 0, "BLOCK": 0}
    for item in evaluated:
        counts[item["verdict"]] = counts.get(item["verdict"], 0) + 1

    order = {"GO": 0, "WARN": 1, "BLOCK": 2}
    evaluated.sort(
        key=lambda x: (order.get(x["verdict"], 3), x["risk_score"], -x["metrics"]["reserve_usd"])
    )
    if only_go:
        evaluated = [x for x in evaluated if x["verdict"] == "GO"]

    return {
        "ok": True,
        "network": "solana",
        "requested_trade_usd": round(float(trade_usd), 2),
        "evaluated_count": len(pools),
        "returned_count": len(evaluated),
        "verdict_counts": counts,
        "pools": evaluated,
    }
