# SyntraSentinel — 90-Second Demo Video Script (Long Tail Hackathon, Track 3: AI Agents)

**Format:** Screen recording (1080p, no camera required, clear audio or captions, target length **75–90 seconds**, well under the 3-minute hackathon limit).

---

## 0:00 – 0:15 | The Problem (Show Dashboard / Terminal)
> **Screen:** Open the live SyntraSentinel Web Dashboard (`http://127.0.0.1:8742` or your Render Live URL).  
> **Voiceover:** "Autonomous Solana AI agents trade long-tail pools every second, yet LLM heuristics hallucinate pool math and get wrecked by sub-$10k liquidity traps, zero-sell honeypots, and 5%+ AMM slippage. Meet **SyntraSentinel**: a zero-LLM, deterministic CoinGecko Onchain preflight agent built for Solana."

## 0:15 – 0:40 | Live CoinGecko Long-Tail Scan (Trending & New Pools)
> **Screen:** Select **"New Long-Tail Solana Pools"**, enter `$250`, click **"Scan Live CoinGecko Pools"**. Highlight a `BLOCK` or `WARN` row (`LOW_LIQUIDITY`, `HIGH_PRICE_IMPACT`, `NEW_POOL_24H`) and then switch to **"Trending Solana Pools"** showing `GO` pools with exact `Max Safe Trade USD`.  
> **Voiceover:** "SyntraSentinel pulls live Solana DEX pools directly from CoinGecko Onchain / GeckoTerminal — supporting both CoinGecko Analyst/Pro keys and zero-key public fallback. In milliseconds, it evaluates 8 deterministic rules: liquidity depth, constant-product AMM price impact in basis points, honeypot buy/sell skew, FDV-to-liquidity stretch, wash trading, and pool age — outputting `GO`, `WARN`, or `BLOCK` plus an exact max safe trade size."

## 0:40 – 1:05 | Native AI Agent MCP + Solana Actions (Blinks v2.2)
> **Screen:** Split terminal showing:
> 1. `python sentinel_cli.py scan --mode trending --limit 3 --trade-usd 250`
> 2. `curl -i http://127.0.0.1:8742/actions.json` and `/api/actions/audit?pool=<live-pool-addr>` showing `X-Action-Version: 2.2` and `X-Blockchain-Ids: solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp`.
> 3. Show `sentinel/mcp_server.py` tools (`scan_solana_longtail_pools`, `audit_solana_pool_risk`, `audit_solana_token_mint`).  
> **Voiceover:** "The exact same deterministic engine runs natively as a **Model Context Protocol (MCP)** server for Claude, Cursor, and autonomous trading loops, and as a non-custodial **Solana Action / Blink v2.2** endpoint — zero private keys, zero hallucinated numbers."

## 1:05 – 1:25 | Verification & Close
> **Screen:** Run `python -m pytest -v` (9/9 passed in <1s) and show the public GitHub repo `github.com/AhaWissenschaft/longtail-solana-sentinel`.  
> **Voiceover:** "Zero third-party runtime dependencies, 100% deterministic test coverage, ready to deploy in one click on Render or Docker. SyntraSentinel gives every Solana AI agent a verifiable safety gate powered by CoinGecko Onchain data."
