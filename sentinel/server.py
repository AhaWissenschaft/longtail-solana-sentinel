"""Zero-dependency HTTP server for SyntraSentinel: Dashboard + REST API + Solana Actions (Blinks)."""

from __future__ import annotations

import argparse
import html
import json
import os
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from sentinel import __version__
from sentinel.coingecko_client import CoinGeckoSolanaClient, validate_solana_address
from sentinel.risk_engine import evaluate_solana_pool, rank_longtail_scan
from sentinel.solana_actions import (
    ACTIONS_CORS_HEADERS,
    build_actions_json,
    build_audit_blink_get,
    build_audit_blink_post_message,
)

SENTINEL_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120">
<rect width="120" height="120" rx="22" fill="#0b1220"/>
<path d="M60 16L98 34V62C98 84 82 99 60 106C38 99 22 84 22 62V34L60 16Z" fill="#111d33" stroke="#14f195" stroke-width="5"/>
<path d="M44 61L55 72L78 47" fill="none" stroke="#14f195" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>
</svg>"""

DASHBOARD_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SyntraSentinel — Autonomous Long-Tail Solana Risk Agent</title>
<style>
body{margin:0;background:#090f1c;color:#e5eefb;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;padding:24px;line-height:1.5}
.wrap{max-width:1120px;margin:0 auto}
h1{margin:0 0 6px;font-size:1.7rem;color:#14f195}
.sub{color:#9db2ce;margin:0 0 18px;font-size:.95rem}
.bar{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:14px;align-items:center}
select,input,button{background:#121e33;color:#e5eefb;border:1px solid #263a5c;border-radius:8px;padding:9px 12px;font-size:.92rem}
button{background:#14f195;color:#08121f;font-weight:700;cursor:pointer;border:none}
button.sec{background:#1a2b49;color:#e5eefb;border:1px solid #2d4672}
button:hover{filter:brightness(1.06)}
.grid{display:grid;grid-template-columns:2fr 1fr;gap:18px;align-items:start}
@media(max-width:920px){.grid{grid-template-columns:1fr}}
table{width:100%;border-collapse:collapse;background:#101a2d;border-radius:12px;overflow:hidden;font-size:.86rem}
th,td{padding:10px 12px;border-bottom:1px solid #1d2d4a;text-align:left}
th{background:#15233c;color:#9db2ce;font-weight:600}
tr.clickable{cursor:pointer}tr.clickable:hover{background:#152540}
.b{display:inline-block;padding:3px 9px;border-radius:999px;font-weight:700;font-size:.76rem}
.GO{background:#0f3a2b;color:#14f195}.WARN{background:#3d2f0e;color:#f5c451}.BLOCK{background:#421520;color:#ff6b81}
.mono{font-family:ui-monospace,Consolas,monospace;font-size:.8rem;color:#8ea7c7;word-break:break-word}
.card{background:#101a2d;border:1px solid #1f3356;border-radius:12px;padding:16px}
.card h3{margin:0 0 8px;color:#14f195;font-size:1.05rem}
pre{background:#090f1c;border:1px solid #1d2d4a;border-radius:8px;padding:10px;overflow:auto;max-height:260px;font-size:.76rem;color:#b8d0ee}
</style></head><body><div class="wrap">
<h1>SyntraSentinel · Solana Long-Tail Risk Preflight Agent</h1>
<p class="sub">Zero-LLM deterministic rug, honeypot, liquidity &amp; AMM slippage preflight powered by CoinGecko Onchain API · Solana Actions (Blinks v2.2) · MCP</p>
<div class="bar">
  <select id="mode"><option value="trending">Trending Solana Pools</option><option value="new">New Long-Tail Solana Pools</option></select>
  <input id="trade" type="number" value="250" min="1" step="50" style="width:110px" title="Trade USD">
  <button id="btn-scan" type="button">Scan Live CoinGecko Pools</button>
  <input id="pool-input" type="text" placeholder="Inspect Solana Pool Base58 Address..." style="flex:1;min-width:240px">
  <button id="btn-inspect" class="sec" type="button">Inspect Blink</button>
  <span id="status" class="mono"></span>
</div>
<div class="grid">
  <table><thead><tr><th>Verdict</th><th>Risk</th><th>Pool</th><th>Reserve USD</th><th>Vol 24h</th><th>Impact</th><th>Max Safe</th><th>Flags</th></tr></thead>
  <tbody id="rows"><tr><td colspan="8" class="mono">Click "Scan Live CoinGecko Pools" to run deterministic preflight...</td></tr></tbody></table>
  <div class="card">
    <h3>Solana Action (Blink v2.2) Inspector</h3>
    <div id="blink-title" style="font-weight:700;margin-bottom:6px">Click any pool row to inspect its live Blink...</div>
    <div id="blink-desc" class="mono" style="margin-bottom:10px"></div>
    <div class="bar" style="margin-bottom:10px">
      <button id="btn-sim" class="sec" type="button" disabled>POST /api/actions/audit</button>
      <a href="/actions.json" target="_blank" class="mono">/actions.json</a>
    </div>
    <pre id="blink-json">{}</pre>
  </div>
</div>
</div><script>
let activePool = "";
function el(tag, cls, txt){ const n = document.createElement(tag); if(cls) n.className = cls; if(txt !== undefined) n.textContent = txt; return n; }
async function inspectPool(addr){
  if(!addr) return;
  activePool = addr;
  document.getElementById('pool-input').value = addr;
  const trade = document.getElementById('trade').value || 250;
  const r = await fetch(`/api/actions/audit?pool=${encodeURIComponent(addr)}&trade_usd=${encodeURIComponent(trade)}`);
  const d = await r.json();
  document.getElementById('blink-title').textContent = d.title || d.error || 'Blink loaded';
  document.getElementById('blink-desc').textContent = d.description || '';
  document.getElementById('blink-json').textContent = JSON.stringify(d, null, 2);
  document.getElementById('btn-sim').disabled = !addr || !!d.error;
}
async function simulateBlinkPost(){
  if(!activePool) return;
  const trade = document.getElementById('trade').value || 250;
  const r = await fetch(`/api/actions/audit?pool=${encodeURIComponent(activePool)}&trade_usd=${encodeURIComponent(trade)}`, {
    method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify({account:'9q6jxacknUEoQvHRYKsZymvtCQLgpj8sZ9z1uTQbHWg8'})
  });
  const d = await r.json();
  document.getElementById('blink-json').textContent = JSON.stringify(d, null, 2);
}
async function loadScan(){
  const mode=document.getElementById('mode').value, trade=document.getElementById('trade').value||250;
  document.getElementById('status').textContent='Scanning CoinGecko Solana pools...';
  const r=await fetch(`/api/scan?mode=${encodeURIComponent(mode)}&limit=12&trade_usd=${encodeURIComponent(trade)}`);
  const d=await r.json();
  document.getElementById('status').textContent=`Source: ${d.data_source||'coingecko'} | GO:${d.verdict_counts?.GO||0} WARN:${d.verdict_counts?.WARN||0} BLOCK:${d.verdict_counts?.BLOCK||0}`;
  const tb=document.getElementById('rows'); tb.innerHTML='';
  const pools = d.pools || [];
  for(const p of pools){
    const tr=document.createElement('tr'); tr.className='clickable';
    tr.addEventListener('click', ()=>inspectPool(p.pool_address));
    const tdV=el('td'); tdV.appendChild(el('span', 'b '+p.verdict, p.verdict)); tr.appendChild(tdV);
    tr.appendChild(el('td', '', p.risk_score+'/100'));
    const tdP=el('td'); tdP.appendChild(el('strong', '', p.name)); tdP.appendChild(el('div', 'mono', p.pool_address.slice(0,8)+'...')); tr.appendChild(tdP);
    tr.appendChild(el('td', '', '$'+Number(p.metrics.reserve_usd).toLocaleString()));
    tr.appendChild(el('td', '', '$'+Number(p.metrics.volume_24h_usd).toLocaleString()));
    tr.appendChild(el('td', '', p.estimated_price_impact_bps+' bps'));
    tr.appendChild(el('td', '', '$'+Number(p.max_safe_trade_usd).toLocaleString()));
    tr.appendChild(el('td', 'mono', (p.flags||[]).map(f=>f.code).join(', ')||'CLEAN'));
    tb.appendChild(tr);
  }
  if(pools.length && !activePool){ inspectPool(pools[0].pool_address); }
}
document.getElementById('btn-scan').addEventListener('click', loadScan);
document.getElementById('btn-inspect').addEventListener('click', ()=>inspectPool(document.getElementById('pool-input').value.trim()));
document.getElementById('btn-sim').addEventListener('click', simulateBlinkPost);
loadScan();
</script></body></html>"""


def make_handler(client: CoinGeckoSolanaClient) -> type[BaseHTTPRequestHandler]:
    class SentinelHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
            return

        def _base_url(self) -> str:
            host = self.headers.get("Host") or "127.0.0.1:8742"
            scheme = "https" if self.headers.get("X-Forwarded-Proto") == "https" else "http"
            return f"{scheme}://{host}"

        def _send_json(self, status: int, payload: dict[str, Any], *, extra_headers: dict[str, str] | None = None) -> None:
            raw = json.dumps(payload, indent=2).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            for k, v in ACTIONS_CORS_HEADERS.items():
                self.send_header(k, v)
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(raw)

        def do_OPTIONS(self) -> None:  # noqa: N802
            self.send_response(204)
            for k, v in ACTIONS_CORS_HEADERS.items():
                self.send_header(k, v)
            self.end_headers()

        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            if path == "/" or path == "/index.html":
                raw = DASHBOARD_HTML.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return

            if path == "/static/sentinel-icon.svg":
                raw = SENTINEL_SVG.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "image/svg+xml")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return

            if path == "/api/health":
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "service": "syntra-sentinel-solana",
                        "version": __version__,
                        "data_source": client.source_label,
                        "solana_actions": True,
                        "mcp_stdio": True,
                    },
                )
                return

            if path == "/actions.json":
                self._send_json(200, build_actions_json())
                return

            if path == "/api/actions/audit":
                pool_addr = (qs.get("pool") or [""])[0].strip()
                trade_usd = float((qs.get("trade_usd") or ["250"])[0] or 250)
                if pool_addr:
                    try:
                        pool = client.fetch_pool(pool_addr)
                        rep = evaluate_solana_pool(pool, trade_usd=trade_usd)
                        self._send_json(200, build_audit_blink_get(self._base_url(), rep))
                    except Exception as exc:
                        self._send_json(400, {"ok": False, "error": str(exc)})
                else:
                    self._send_json(200, build_audit_blink_get(self._base_url(), None))
                return

            if path == "/api/scan":
                mode = (qs.get("mode") or ["trending"])[0].lower()
                limit = int((qs.get("limit") or ["10"])[0] or 10)
                trade_usd = float((qs.get("trade_usd") or ["250"])[0] or 250)
                only_go = (qs.get("only_go") or ["false"])[0].lower() in ("1", "true", "yes")
                try:
                    pools = client.fetch_new_pools(limit=limit) if mode == "new" else client.fetch_trending_pools(limit=limit)
                    res = rank_longtail_scan(pools, trade_usd=trade_usd, only_go=only_go)
                    res["mode"] = mode
                    res["data_source"] = client.source_label
                    self._send_json(200, res)
                except Exception as exc:
                    self._send_json(502, {"ok": False, "error": str(exc)})
                return

            if path.startswith("/api/audit/pool/"):
                addr = path[len("/api/audit/pool/"):].strip("/")
                trade_usd = float((qs.get("trade_usd") or ["250"])[0] or 250)
                try:
                    pool = client.fetch_pool(addr)
                    rep = evaluate_solana_pool(pool, trade_usd=trade_usd)
                    rep["data_source"] = client.source_label
                    self._send_json(200, rep)
                except ValueError as exc:
                    self._send_json(400, {"ok": False, "error": str(exc)})
                except Exception as exc:
                    self._send_json(502, {"ok": False, "error": str(exc)})
                return

            if path.startswith("/api/audit/token/"):
                mint = path[len("/api/audit/token/"):].strip("/")
                trade_usd = float((qs.get("trade_usd") or ["250"])[0] or 250)
                try:
                    pools = client.fetch_token_pools(mint, limit=10)
                    res = rank_longtail_scan(pools, trade_usd=trade_usd)
                    res["token_mint"] = mint
                    res["data_source"] = client.source_label
                    self._send_json(200, res)
                except ValueError as exc:
                    self._send_json(400, {"ok": False, "error": str(exc)})
                except Exception as exc:
                    self._send_json(502, {"ok": False, "error": str(exc)})
                return

            self._send_json(404, {"ok": False, "error": f"Unknown route: {html.escape(path)}"})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlsplit(self.path)
            qs = urllib.parse.parse_qs(parsed.query)
            if parsed.path != "/api/actions/audit":
                self._send_json(404, {"ok": False, "error": "Not found"})
                return
            length = int(self.headers.get("Content-Length") or "0")
            body_raw = self.rfile.read(min(length, 65536)).decode("utf-8", "replace") if length > 0 else "{}"
            try:
                body = json.loads(body_raw) if body_raw.strip() else {}
            except json.JSONDecodeError:
                self._send_json(400, {"ok": False, "error": "Invalid JSON body"})
                return

            pool_addr = (qs.get("pool") or [body.get("pool") or ""])[0].strip()
            trade_raw = (qs.get("trade_usd") or [body.get("trade_usd") or "250"])[0]
            account = str(body.get("account") or "").strip()
            try:
                validate_solana_address(pool_addr)
                trade_usd = float(trade_raw)
                pool = client.fetch_pool(pool_addr)
                rep = evaluate_solana_pool(pool, trade_usd=trade_usd)
                self._send_json(200, build_audit_blink_post_message(rep, account=account))
            except ValueError as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
            except Exception as exc:
                self._send_json(502, {"ok": False, "error": str(exc)})

    return SentinelHandler


def main() -> int:
    env_port = os.environ.get("PORT")
    default_host = "0.0.0.0" if env_port else "127.0.0.1"
    default_port = int(env_port) if (env_port and env_port.isdigit()) else 8742
    parser = argparse.ArgumentParser(description="SyntraSentinel Solana Long-Tail Risk HTTP & Blink Server")
    parser.add_argument("--host", default=default_host)
    parser.add_argument("--port", type=int, default=default_port)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), make_handler(CoinGeckoSolanaClient()))
    print(f"SyntraSentinel listening on http://{args.host}:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
