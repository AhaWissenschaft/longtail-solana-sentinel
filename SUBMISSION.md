# CoinGecko × Superteam Long Tail Hackathon — Ready-to-Submit Entry

- **Event:** CoinGecko × Superteam Long Tail Hackathon (Prize Pool: `$125,000+`, Deadline: **December 15, 2026**, Winners: December 22, 2026)
- **Target Track:** **Track 3 — AI Agents**
- **Project Name:** SyntraSentinel — Autonomous Long-Tail Solana Risk & Preflight Agent
- **Live Demo URL (Fly.io Failover · Active):** https://longtail-solana-sentinel.fly.dev *(legacy Render URL `longtail-solana-sentinel.onrender.com` suspended)*
  - `/api/health`: `https://longtail-solana-sentinel.fly.dev/api/health`
  - `/actions.json`: `https://longtail-solana-sentinel.fly.dev/actions.json`
  - `/api/actions/audit`: `https://longtail-solana-sentinel.fly.dev/api/actions/audit`
  - `/api/scan`: `https://longtail-solana-sentinel.fly.dev/api/scan`
- **Hosting Note:** Hosted on Render Free Tier — first request after 15 minutes of inactivity may take ~30–60s to wake up.
- **Payout Wallet (Solana):** `9q6jxacknUEoQvHRYKsZymvtCQLgpj8sZ9z1uTQbHWg8`
- **Local Repo Path:** `C:\Users\SirWilliam\.gemini\antigravity\scratch\longtail-solana-sentinel`
- **Test Status:** `11/11 pytest PASSED` + verified live CoinGecko/GeckoTerminal Solana mainnet scan (`TWO / SOL`, `QEPE / WBTC`, `Punch / SOL`, `MOONCAT / WBTC`, `bob / SOL`).

---

## Mandatory Hackathon Checklist (CoinGecko × Superteam Long Tail Hackathon — Track 3: AI Agents)
- [x] **Core CoinGecko Integration:** Live Solana Onchain DEX pool data (`trending_pools`, `new_pools`, `pools/{addr}`, `tokens/{mint}/pools`) with Pro/Analyst `COINGECKO_API_KEY` + zero-key GeckoTerminal v2 fallback.
- [x] **Meaningful Solana Integration:** Standards-compliant Solana Actions / Blinks v2.2 (`/actions.json`, `GET/POST /api/actions/audit`, `X-Action-Version: 2.2`, `X-Blockchain-Ids: solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp`) + strict Base58 address validation + MCP stdio server for autonomous Solana agents.
- [x] **Public GitHub Repo & README:** `https://github.com/AhaWissenschaft/longtail-solana-sentinel` with comprehensive `README.md`, `render.yaml`, `Dockerfile`, and deterministic tests + live Anti-Mock Audit PASS.
- [x] **Public Live Demo URL (Render Blueprint):** `https://longtail-solana-sentinel.onrender.com` (`/`, `/api/health`, `/actions.json`, `/api/actions/audit`, `/api/scan`). Hosted on Render Free Tier — first request after 15 minutes of inactivity may take ~30–60s to wake up.
- [ ] **Demo Video (< 3 min, pending upload):** Record 90-second screen demo using [`DEMO_SCRIPT_90S.md`](./DEMO_SCRIPT_90S.md) and attach published video URL (pending MP4 generation/upload).
- [ ] **Superteam Form Submission (Manual before Dec 15, 2026):** Submit Repo URL + Live URL (`https://longtail-solana-sentinel.onrender.com`) + Demo Video + Solana Wallet (`9q6jxacknUEoQvHRYKsZymvtCQLgpj8sZ9z1uTQbHWg8`) in Track 3 (AI Agents). Optional: post demo clip on X tagging `@coingecko` & `@SuperteamEarn`.

---

## Submission Pitch (Copy-Paste into Superteam Earn)

**One-Line Pitch:**  
A 100% deterministic, zero-LLM CoinGecko Onchain preflight agent (CLI + MCP + Solana Blinks v2.2) that protects autonomous Solana trading agents from long-tail rug pulls, zero-sell honeypots, wash-traded pools, and >2% AMM slippage traps before execution. *(Note: Live demo is hosted on Render Free Tier — first request after idle may take ~30s to wake up.)*

**Problem Solved:**  
CoinGecko indexes 51M+ onchain tokens and thousands of newly launched Solana pools every day. While AI agents can easily trigger swaps, LLM heuristics hallucinate pool math and routinely get wrecked on shallow long-tail pools (<$10k reserve), sell-locked honeypots, and inflated FDV/liquidity ratios.

**What SyntraSentinel Delivers:**
1. **CoinGecko Onchain + GeckoTerminal Dual-Tier Client:** Works out of the box on Solana mainnet with optional `COINGECKO_API_KEY` (Analyst/Pro) upgrade.
2. **Deterministic Zero-LLM Risk Engine:** Evaluates 8 verifiable risk signals (`EXTREME_LOW_LIQUIDITY`, `CRITICAL_PRICE_IMPACT`, `HONEYPOT_ZERO_SELLS`, `EXTREME_BUY_SELL_SKEW`, `EXTREME_FDV_LIQUIDITY_RATIO`, `WASH_TRADING_SIGNAL`, `ULTRA_FRESH_POOL`, `EXTREME_VOLATILITY`), returning `GO / WARN / BLOCK` and exact `max_safe_trade_usd` (<=1% AMM price impact).
3. **3 Native Agent & Solana Interfaces:**
   - **MCP Server (`python -m sentinel.mcp_server`)** exposing `scan_solana_longtail_pools`, `audit_solana_pool_risk`, and `audit_solana_token_mint`.
   - **Solana Actions / Blinks v2.2 (`/actions.json`, `/api/actions/audit`)** with non-custodial preflight messages and strict CORS/CAIP-2 headers.
   - **Live Dashboard & CLI (`python -m sentinel.server`, `sentinel_cli.py`)** with zero third-party runtime dependencies.

---

## Superteam Earn Submission Kit (Copy-Paste Ready — Track 3: AI Agents)

- **Repository URL:** `https://github.com/AhaWissenschaft/longtail-solana-sentinel`
- **Live Demo URL:** `https://longtail-solana-sentinel.onrender.com` *(Hosted on Render Free Tier — first request after 15 minutes of inactivity may take ~30–60s to wake up.)*
- **Solana Actions Endpoints:** `https://longtail-solana-sentinel.onrender.com/actions.json` · `https://longtail-solana-sentinel.onrender.com/api/actions/audit` · `https://longtail-solana-sentinel.onrender.com/api/health`
- **1-Click Render Blueprint Deploy:** `https://render.com/deploy?repo=https://github.com/AhaWissenschaft/longtail-solana-sentinel` *(Free Plan `$0`)*
- **Submission Portal:** `https://superteam.fun/earn/hackathon/long-tail` (**Deadline:** December 15, 2026, 23:59 UTC)
- **Suggested Tags / Skills:** `AI`, `Python`, `Solana`, `Backend`, `APIs`, `MCP`, `Solana Actions`
- **Demo Video Guide (< 90s):** [`DEMO_SCRIPT_90S.md`](./DEMO_SCRIPT_90S.md)
- **Payout Wallet (Solana):** `9q6jxacknUEoQvHRYKsZymvtCQLgpj8sZ9z1uTQbHWg8`
