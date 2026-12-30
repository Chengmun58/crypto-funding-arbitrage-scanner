"""
Crypto Cross-Exchange Funding Rate & Spot Arbitrage Scanner (Apify Actor).

Scans live perpetual funding rates and spot prices across:
- Perpetuals: Hyperliquid (global DEX, 1h normalized to 8h), Binance, Bybit, Gate.io, KuCoin
- Spot: Binance (with global data-api.binance.vision fallback), Bybit, OKX

Zero proxy cost. Built-in liquidity filtering and ticker-collision guards.
Compatible with Apify Pay-Per-Event (apify-default-dataset-item), n8n, Make, and MCP AI Agents.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import logging
import sys
from typing import Any

try:
    import httpx
except ImportError:  # pragma: no cover - stdlib fallback for minimal local checks
    httpx = None  # type: ignore

try:
    from apify import Actor
except ImportError:  # pragma: no cover - allows standalone local testing
    Actor = None  # type: ignore

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("crypto-arb-scanner")

HEADERS = {"User-Agent": "Mozilla/5.0 CryptoArbScanner/1.0"}


async def http_get_json(client: Any, url: str, timeout: float = 12.0) -> Any:
    if client is not None:
        resp = await client.get(url, timeout=timeout, headers=HEADERS)
        resp.raise_for_status()
        return resp.json()
    import urllib.request

    def _sync_get():
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))

    return await asyncio.to_thread(_sync_get)


async def http_post_json(client: Any, url: str, payload: dict[str, Any], timeout: float = 12.0) -> Any:
    if client is not None:
        resp = await client.post(url, json=payload, timeout=timeout, headers=HEADERS)
        resp.raise_for_status()
        return resp.json()
    import urllib.request

    def _sync_post():
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={**HEADERS, "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))

    return await asyncio.to_thread(_sync_post)


def _norm_kucoin(sym: str) -> str:
    if not sym.endswith("USDTM"):
        return ""
    base = sym[:-5]
    if base == "XBT":
        base = "BTC"
    return f"{base}USDT"


async def fetch_perpetuals(client: Any, min_vol: float) -> tuple[dict[str, dict[str, dict[str, float]]], list[str]]:
    """Return {symbol: {exchange: {p, fr_8h_pct, vol}}} and list of active exchanges."""
    books: dict[str, dict[str, dict[str, float]]] = {}
    active: list[str] = []

    def add(ex: str, sym: str, price: float, fr_8h_decimal: float, vol_usd: float) -> None:
        if not sym.endswith("USDT") or price <= 0 or vol_usd < min_vol:
            return
        books.setdefault(sym, {})[ex] = {
            "p": price,
            "fr": fr_8h_decimal * 100.0,  # 8h funding rate in percent
            "vol": vol_usd,
        }

    async def load_hyperliquid() -> None:
        data = await http_post_json(client, "https://api.hyperliquid.xyz/info", {"type": "metaAndAssetCtxs"})
        universe = data[0].get("universe", [])
        ctxs = data[1]
        count = 0
        for meta, ctx in zip(universe, ctxs):
            name = str(meta.get("name", "")).upper()
            if not name:
                continue
            price = float(ctx.get("markPx") or 0)
            # Hyperliquid funding is hourly -> multiply by 8 for 8h equivalent
            fr_1h = float(ctx.get("funding") or 0)
            vol = float(ctx.get("dayNtlVlm") or 0)
            add("Hyperliquid", f"{name}USDT", price, fr_1h * 8.0, vol)
            count += 1
        if count:
            active.append("Hyperliquid")

    async def load_binance() -> None:
        prem, t24 = await asyncio.gather(
            http_get_json(client, "https://fapi.binance.com/fapi/v1/premiumIndex"),
            http_get_json(client, "https://fapi.binance.com/fapi/v1/ticker/24hr"),
        )
        vmap = {x["symbol"]: float(x.get("quoteVolume") or 0) for x in t24}
        for p in prem:
            sym = p.get("symbol", "")
            add("Binance", sym, float(p.get("markPrice") or 0), float(p.get("lastFundingRate") or 0), vmap.get(sym, 0.0))
        active.append("Binance")

    async def load_bybit() -> None:
        data = await http_get_json(client, "https://api.bybit.com/v5/market/tickers?category=linear")
        for r in data.get("result", {}).get("list", []):
            fr = r.get("fundingRate")
            if fr in (None, ""):
                continue
            add("Bybit", r.get("symbol", ""), float(r.get("lastPrice") or 0), float(fr), float(r.get("turnover24h") or 0))
        active.append("Bybit")

    async def load_gate() -> None:
        contracts, tickers = await asyncio.gather(
            http_get_json(client, "https://api.gateio.ws/api/v4/futures/usdt/contracts"),
            http_get_json(client, "https://api.gateio.ws/api/v4/futures/usdt/tickers"),
        )
        vmap = {
            x["contract"]: float(x.get("volume_24h_settle") or x.get("volume_24h_quote") or 0)
            for x in tickers
        }
        for r in contracts:
            cname = r.get("name", "")
            if not cname.endswith("_USDT"):
                continue
            add("Gate.io", cname.replace("_", ""), float(r.get("mark_price") or 0), float(r.get("funding_rate") or 0), vmap.get(cname, 0.0))
        active.append("Gate.io")

    async def load_kucoin() -> None:
        data = await http_get_json(client, "https://api-futures.kucoin.com/api/v1/contracts/active")
        for r in data.get("data", []):
            sym = _norm_kucoin(r.get("symbol", ""))
            if not sym:
                continue
            add("KuCoin", sym, float(r.get("markPrice") or 0), float(r.get("fundingFeeRate") or 0), float(r.get("turnoverOf24h") or 0))
        active.append("KuCoin")

    tasks = [load_hyperliquid(), load_binance(), load_bybit(), load_gate(), load_kucoin()]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    for res in results:
        if isinstance(res, Exception):
            logger.warning("Perpetual source skipped: %s", res)

    return books, sorted(set(active))


async def fetch_spot(client: Any, min_vol: float) -> tuple[dict[str, dict[str, dict[str, float]]], list[str]]:
    books: dict[str, dict[str, dict[str, float]]] = {}
    active: list[str] = []

    def add(ex: str, sym: str, price: float, vol_usd: float) -> None:
        if not sym.endswith("USDT") or price <= 0 or vol_usd < min_vol:
            return
        books.setdefault(sym, {})[ex] = {"p": price, "vol": vol_usd}

    async def load_binance_spot() -> None:
        # Use data-api.binance.vision mirror (works globally including US cloud data centers)
        try:
            rows = await http_get_json(client, "https://data-api.binance.vision/api/v3/ticker/24hr")
        except Exception:
            rows = await http_get_json(client, "https://api.binance.com/api/v3/ticker/24hr")
        for x in rows:
            add("Binance", x.get("symbol", ""), float(x.get("lastPrice") or 0), float(x.get("quoteVolume") or 0))
        active.append("Binance")

    async def load_bybit_spot() -> None:
        data = await http_get_json(client, "https://api.bybit.com/v5/market/tickers?category=spot")
        for x in data.get("result", {}).get("list", []):
            add("Bybit", x.get("symbol", ""), float(x.get("lastPrice") or 0), float(x.get("turnover24h") or 0))
        active.append("Bybit")

    async def load_okx_spot() -> None:
        data = await http_get_json(client, "https://www.okx.com/api/v5/market/tickers?instType=SPOT")
        for x in data.get("data", []):
            inst = x.get("instId", "")
            if not inst.endswith("-USDT"):
                continue
            add("OKX", inst.replace("-", ""), float(x.get("last") or 0), float(x.get("volCcy24h") or 0))
        active.append("OKX")

    results = await asyncio.gather(load_binance_spot(), load_bybit_spot(), load_okx_spot(), return_exceptions=True)
    for res in results:
        if isinstance(res, Exception):
            logger.warning("Spot source skipped: %s", res)

    return books, sorted(set(active))


async def run_scan(actor_input: dict[str, Any]) -> list[dict[str, Any]]:
    mode = str(actor_input.get("mode", "both"))
    min_vol = float(actor_input.get("minVolumeUsd", 8_000_000))
    min_apr = float(actor_input.get("minFundingSpreadApr", 15.0))
    min_spot = float(actor_input.get("minSpotSpreadPct", 0.05))
    fee_pct = float(actor_input.get("roundTripFeePct", 0.15))
    max_results = int(actor_input.get("maxResults", 25))

    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    output: list[dict[str, Any]] = []

    client_ctx = httpx.AsyncClient(follow_redirects=True) if httpx is not None else None
    try:
        client = await client_ctx.__aenter__() if client_ctx is not None else None

        if mode in ("both", "funding_spread"):
            perp_books, active_perp = await fetch_perpetuals(client, min_vol)
            logger.info("Active perpetual exchanges (%d): %s", len(active_perp), ", ".join(active_perp))
            funding_rows: list[dict[str, Any]] = []
            for sym, ex_map in perp_books.items():
                if len(ex_map) < 2:
                    continue
                prices = [v["p"] for v in ex_map.values()]
                # Guard against same-ticker different-token collisions
                if max(prices) / min(prices) > 1.05:
                    continue
                items = list(ex_map.items())
                short_ex, short_d = max(items, key=lambda kv: kv[1]["fr"])
                long_ex, long_d = min(items, key=lambda kv: kv[1]["fr"])
                spread_8h = short_d["fr"] - long_d["fr"]
                apr = spread_8h * 3.0 * 365.0
                if apr < min_apr:
                    continue
                daily_pct = spread_8h * 3.0
                be_days = round(fee_pct / daily_pct, 2) if daily_pct > 0.0001 else None
                price_gap = (short_d["p"] / long_d["p"] - 1.0) * 100.0
                min_pair_vol = round(min(short_d["vol"], long_d["vol"]), 2)
                funding_rows.append({
                    "opportunityType": "funding_spread",
                    "symbol": sym,
                    "shortOrSellExchange": short_ex,
                    "longOrBuyExchange": long_ex,
                    "shortFundingRatePct": round(short_d["fr"], 4),
                    "longFundingRatePct": round(long_d["fr"], 4),
                    "fundingSpread8hPct": round(spread_8h, 4),
                    "estimatedSpreadAprPct": round(apr, 2),
                    "spotBuyPrice": round(long_d["p"], 6),
                    "spotSellPrice": round(short_d["p"], 6),
                    "priceGapPct": round(price_gap, 4),
                    "estimatedNetProfitPct": None,
                    "feeBreakEvenDays": be_days,
                    "min24hVolumeUsd": min_pair_vol,
                    "recommendedAction": f"Short 1x {sym} on {short_ex} ({short_d['fr']:+.4f}%) + Long 1x on {long_ex} ({long_d['fr']:+.4f}%)",
                    "scannedAtUtc": ts,
                })
            funding_rows.sort(key=lambda x: x["estimatedSpreadAprPct"], reverse=True)
            output.extend(funding_rows[:max_results])

        if mode in ("both", "spot_spread"):
            spot_books, active_spot = await fetch_spot(client, max(1_000_000.0, min_vol * 0.5))
            logger.info("Active spot exchanges (%d): %s", len(active_spot), ", ".join(active_spot))
            spot_rows: list[dict[str, Any]] = []
            for sym, smap in spot_books.items():
                if len(smap) < 2:
                    continue
                items = list(smap.items())
                buy_ex, buy_d = min(items, key=lambda kv: kv[1]["p"])
                sell_ex, sell_d = max(items, key=lambda kv: kv[1]["p"])
                gross_pct = (sell_d["p"] / buy_d["p"] - 1.0) * 100.0
                if gross_pct < min_spot or gross_pct > 8.0:
                    continue
                net_pct = gross_pct - fee_pct
                spot_rows.append({
                    "opportunityType": "spot_spread",
                    "symbol": sym,
                    "shortOrSellExchange": sell_ex,
                    "longOrBuyExchange": buy_ex,
                    "shortFundingRatePct": None,
                    "longFundingRatePct": None,
                    "fundingSpread8hPct": None,
                    "estimatedSpreadAprPct": None,
                    "spotBuyPrice": round(buy_d["p"], 6),
                    "spotSellPrice": round(sell_d["p"], 6),
                    "priceGapPct": round(gross_pct, 4),
                    "estimatedNetProfitPct": round(net_pct, 4),
                    "feeBreakEvenDays": None,
                    "min24hVolumeUsd": round(min(buy_d["vol"], sell_d["vol"]), 2),
                    "recommendedAction": f"Buy {sym} spot on {buy_ex} @ {buy_d['p']} -> Sell on {sell_ex} @ {sell_d['p']} ({gross_pct:+.3f}% gross)",
                    "scannedAtUtc": ts,
                })
            spot_rows.sort(key=lambda x: x["priceGapPct"], reverse=True)
            output.extend(spot_rows[:max_results])
    finally:
        if client_ctx is not None:
            await client_ctx.__aexit__(None, None, None)

    return output


async def main() -> None:
    if Actor is not None:
        async with Actor:
            actor_input = await Actor.get_input() or {}
            rows = await run_scan(actor_input)
            if rows:
                await Actor.push_data(rows)
            Actor.log.info(f"Pushed {len(rows)} verified arbitrage opportunities to dataset.")
    else:
        rows = await run_scan({"mode": "both", "minVolumeUsd": 8_000_000, "maxResults": 15})
        print(json.dumps(rows[:10], indent=2))
        print(f"Total verified opportunities found: {len(rows)}", file=sys.stderr)


if __name__ == "__main__":
    asyncio.run(main())
