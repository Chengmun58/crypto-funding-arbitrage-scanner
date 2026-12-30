# Crypto Cross-Exchange Funding Rate & Spot Arbitrage Scanner

Scan **real-time delta-neutral perpetual funding rate spreads** and **cross-exchange spot price spreads** across top global crypto exchanges — with **zero proxy costs**, automatic liquidity filtering, ticker-collision protection, and clean JSON output ready for **n8n, Make, Zapier, quantitative dashboards, and MCP AI Agents**.

## Supported Exchanges
- **Perpetual Futures (Funding Rate Spreads):** Hyperliquid (1h funding normalized to 8h), Binance, Bybit, Gate.io, KuCoin
- **Spot Markets (Price Spreads):** Binance (via global `data-api.binance.vision` mirror), Bybit, OKX

> Built for cloud execution: gracefully handles regional API limits so runs succeed reliably even from US data centers with zero residential proxies.

## Why Use This Actor?
1. **Delta-Neutral Funding Rate Arbitrage:** Identifies pairs where you can Short 1x on the high-funding exchange and Long 1x on the low/negative-funding exchange to harvest the 8-hour funding spread without betting on directional price movement.
2. **Built-in Anti-Trap & Liquidity Guards:**
   - Filters both exchanges by configurable minimum 24h trading volume (`minVolumeUsd`, default `$8,000,000`).
   - Automatically excludes delisted/stale markets and same-ticker token collisions (price divergence > 5% on perps or > 8% on spot).
3. **Actionable Metrics Out of the Box:**
   - `fundingSpread8hPct` & `estimatedSpreadAprPct`
   - `feeBreakEvenDays` (exact days to recover your configured round-trip fees)
   - `estimatedNetProfitPct` for spot arbitrage after trading fees
   - Human- & LLM-readable `recommendedAction` field for instant alerts or MCP agent reasoning.

## Example Output

```json
{
  "opportunityType": "funding_spread",
  "symbol": "TAOUSDT",
  "shortOrSellExchange": "Binance",
  "longOrBuyExchange": "Bybit",
  "shortFundingRatePct": 0.005,
  "longFundingRatePct": -0.1366,
  "fundingSpread8hPct": 0.1416,
  "estimatedSpreadAprPct": 155.05,
  "spotBuyPrice": 156.12,
  "spotSellPrice": 156.18,
  "priceGapPct": 0.0384,
  "estimatedNetProfitPct": null,
  "feeBreakEvenDays": 0.35,
  "min24hVolumeUsd": 101200000.0,
  "recommendedAction": "Short 1x TAOUSDT on Binance (+0.0050%) + Long 1x on Bybit (-0.1366%)",
  "scannedAtUtc": "2026-12-30T13:30:00Z"
}
```

## Popular Automations
- **Telegram / Slack / Discord Alerts (via n8n or Make):** Schedule every 15 minutes and notify whenever `estimatedSpreadAprPct > 50` and `min24hVolumeUsd > 20000000`.
- **AI Trading Research Agents (MCP):** Connect directly to Claude, Cursor, or custom agents via Apify's MCP server so agents can query live cross-exchange funding yields on demand.

## Risk Disclaimer
Funding rates fluctuate dynamically every 1–8 hours and can flip negative. Always verify live order-book depth, withdrawal status, margin requirements, and exchange fees before placing live trades. This tool is for data analysis and research only and does not constitute financial advice.
