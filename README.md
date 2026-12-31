# Crypto Arbitrage & Funding Rate Scanner (6 Exchanges)

<p align="left"><img src="https://chengmun58.github.io/pulselab-studio-portfolio/icons/crypto-arb.png" alt="Crypto Arbitrage & Funding Rate Scanner (6 Exchanges)" width="72" height="72" style="border-radius:14px;" /></p>

Scan **real-time delta-neutral perpetual funding rate spreads** and **cross-exchange spot price spreads** across 6 top global crypto exchanges in under 5 seconds — with **zero proxy costs**, automatic liquidity filtering, ticker-collision guards, and clean JSON/CSV output ready for **n8n, Make, Python quant bots, and MCP AI Agents**.

## Supported Exchanges
- **Perpetual Futures (Funding Rate Spreads):** Hyperliquid (1h funding normalized to 8h), Binance, Bybit, Gate.io, KuCoin
- **Spot Markets (Price Spreads):** Binance (via global `data-api.binance.vision` mirror), Bybit, OKX

> **Cloud-resilient by design:** Gracefully skips any regionally restricted endpoint without failing the run, ensuring 100% uptime from US and EU data centers with zero residential proxies.

## Input Parameters

| Parameter | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `mode` | string | `"both"` | `"both"`, `"funding_spread"`, or `"spot_spread"` |
| `minVolumeUsd` | integer | `8000000` | Minimum 24h trading volume on **both** exchanges to filter illiquid pairs |
| `minFundingSpreadApr` | number | `15` | Minimum annualized funding spread APR (%) to include |
| `minSpotSpreadPct` | number | `0.05` | Minimum gross spot price spread (%) to include |
| `roundTripFeePct` | number | `0.15` | Round-trip trading fee (%) used to calculate fee break-even days & net profit |
| `maxResults` | integer | `25` | Maximum top-ranked opportunities returned per mode |

## Example Output

```json
{
  "opportunityType": "funding_spread",
  "symbol": "TAOUSDT",
  "shortOrSellExchange": "Binance",
  "longOrBuyExchange": "Bybit",
  "shortFundingRatePct": 0.005,
  "longFundingRatePct": -0.128,
  "fundingSpread8hPct": 0.133,
  "estimatedSpreadAprPct": 145.67,
  "spotBuyPrice": 156.58,
  "spotSellPrice": 156.449091,
  "priceGapPct": -0.0836,
  "estimatedNetProfitPct": null,
  "feeBreakEvenDays": 0.38,
  "min24hVolumeUsd": 101791585.17,
  "recommendedAction": "Short 1x TAOUSDT on Binance (+0.0050%) + Long 1x on Bybit (-0.1280%)",
  "scannedAtUtc": "2026-12-30T13:39:05Z"
}
```

## Quick Integration (Python & MCP AI Agents)

```python
from apify_client import ApifyClient

client = ApifyClient("<YOUR_APIFY_TOKEN>")
run = client.actor("pulselabbbb/crypto-funding-arbitrage-scanner").call(run_input={
    "mode": "both",
    "minVolumeUsd": 10000000,
    "minFundingSpreadApr": 20,
    "maxResults": 15,
})
for item in client.dataset(run["defaultDatasetId"]).iterate_items():
    print(item["symbol"], item["estimatedSpreadAprPct"], item["recommendedAction"])
```

- **AI Agents (Apify MCP):** Includes formal `input_schema.json`, `output_schema.json`, and `dataset_schema.json` so Claude, Cursor, LangChain, and OpenAI agents can discover and query live spreads automatically.
- **n8n / Make Alerts:** Schedule every 15 minutes and trigger Telegram/Discord alerts whenever `estimatedSpreadAprPct >= 50` and `min24hVolumeUsd >= 20000000`.

## Pricing & Cost Transparency
- **Zero Start Fee (Pay-Per-Result):** `$0.00` start fee + `$0.002` per verified arbitrage opportunity returned (`$2` per 1,000 signals). Built-in `$2` default max-charge safety cap. If 0 opportunities match your filters, you pay `$0`.
- **Zero proxy fees:** Runs on lightweight 512 MB compute in ~4–6 seconds.

## FAQ
- **Does this prevent fake same-ticker collisions?** Yes. Any pair where mark prices diverge by >5% on perpetuals or >8% on spot across exchanges is automatically filtered out.
- **Is this financial advice?** No. Funding rates change every 1–8 hours. Always verify live order-book depth, transfer networks, and margin rules before trading.
