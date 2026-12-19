# SyntraSentinel — Autonomous Long-Tail Solana Risk & Preflight Agent

**Built for the CoinGecko × Superteam Long Tail Hackathon (Track 3: AI Agents · Dec 2026).**

**Live Deployment (Fly.io Failover · Active):** https://longtail-solana-sentinel.fly.dev
- **Dashboard & API:** `https://longtail-solana-sentinel.fly.dev/`
- **Health Check:** `https://longtail-solana-sentinel.fly.dev/api/health`
- **Live Pool Scan:** `https://longtail-solana-sentinel.fly.dev/api/scan`
- **Solana Actions Manifest:** `https://longtail-solana-sentinel.fly.dev/actions.json`
- **Solana Blink Endpoint:** `https://longtail-solana-sentinel.fly.dev/api/actions/audit`
- *(Legacy Render URL `https://longtail-solana-sentinel.onrender.com` is currently suspended; use the `.fly.dev` live mirror above.)*

> Hosted on Fly.io Auto-Stop — first request after inactivity wakes up in a few seconds.
> **Jury / Reviewer Note:** Live endpoints above are active on `https://longtail-solana-sentinel.fly.dev`! You can also verify the full engine locally in 5 seconds with zero API keys (`python -m sentinel.server --port 8742` or `python -m pytest -v`) or watch the 90s demo video in [GitHub Releases](https://github.com/AhaWissenschaft/longtail-solana-sentinel/releases).

SyntraSentinel is a **100% deterministic, zero-LLM pre-execution safety agent** for long-tail Solana DEX pools. Powered by **CoinGecko Onchain / GeckoTerminal Solana pool data**, it evaluates liquidity depth, constant-product AMM price impact, honeypot buy/sell asymmetry, FDV-to-liquidity distortion, wash-trading ratios, and pool freshness in milliseconds — exposing the exact same engine over **CLI**, **Solana Actions (Blinks v2.2)**, **HTTP/Dashboard**, and **Model Context Protocol (MCP)**.

## Why It Matters for Long-Tail Solana AI Agents
Autonomous trading and routing agents on Solana routinely lose capital to thin-liquidity long-tail pools, zero-sell honeypots, inflated FDV traps, and >5% slippage swaps. SyntraSentinel gives every agent a deterministic, non-hallucinating `GO / WARN / BLOCK` gate with an exact `max_safe_trade_usd` cap **before** signing any swap.

## Architecture
- `sentinel/coingecko_client.py` — Read-only Solana onchain client supporting CoinGecko Pro/Analyst API (`COINGECKO_API_KEY` + `COINGECKO_API_TIER=pro`) with automatic zero-key fallback to GeckoTerminal v2. Strict Base58 validation prevents SSRF/path injection.
- `sentinel/risk_engine.py` — Zero-LLM risk scoring (`0..100`), 8 deterministic risk rules, constant-product AMM price-impact estimation (`bps`), and `max_safe_trade_usd` calculation.
- `sentinel/solana_actions.py` — Standards-compliant Solana Actions / Blinks v2.2 (`/actions.json`, `GET/POST /api/actions/audit`, `X-Action-Version: 2.2`, `X-Blockchain-Ids: solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp`).
- `sentinel/mcp_server.py` — Stdio JSON-RPC 2.0 MCP server (`scan_solana_longtail_pools`, `audit_solana_pool_risk`, `audit_solana_token_mint`).
- `sentinel/server.py` — Zero-dependency HTTP server + live dark-mode dashboard.

## Quickstart (Zero External Dependencies)
```bash
# 1. Run deterministic test suite
python -m pytest -v

# 2. Scan live trending Solana long-tail pools ($250 candidate swap)
python sentinel_cli.py scan --mode trending --limit 10 --trade-usd 250

# 3. Scan newly launched Solana pools (filter safe GO pools only)
python sentinel_cli.py scan --mode new --limit 20 --trade-usd 100 --only-go

# 4. Launch Dashboard + REST API + Solana Actions (Blinks) server
python -m sentinel.server --port 8742

# 5. Launch stdio MCP server for Claude / Cursor / AI agents
python -m sentinel.mcp_server
```

Optional CoinGecko Analyst/Pro configuration:
```bash
export COINGECKO_API_KEY="your-key"
export COINGECKO_API_TIER="pro"
```

## One-Click Deployment (Render / Docker)
[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/AhaWissenschaft/longtail-solana-sentinel)

- **Fly.io configuration:** [`fly.toml`](./fly.toml) tracks the existing Fly app, HTTP port `8742`, `/api/health` readiness check, HTTPS and auto-stop/auto-start settings. The live host must still be verified independently after deployment; this repository file alone does not prove a running instance.
- **Legacy Render Blueprint:** [`render.yaml`](./render.yaml) is retained for reference. The Render endpoint is marked suspended and is not the active deployment target.
- **Docker:**
  ```bash
  docker build -t syntra-sentinel .
  docker run -p 8742:8742 syntra-sentinel
  ```

## Hackathon Demo & Submission Materials
- 90-second demo script (< 3 min limit): [`DEMO_SCRIPT_90S.md`](./DEMO_SCRIPT_90S.md)
- Full hackathon checklist & submission pitch: [`SUBMISSION.md`](./SUBMISSION.md)

## Disclaimer
SyntraSentinel is a deterministic technical risk preflight tool (`is_financial_advice: false`). It never requests private keys, never custodies funds, and never executes swaps on your behalf.
