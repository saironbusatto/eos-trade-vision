---
title: Theory 2 Trailing-Stop Trend
aliases:
  - Theory 2 Trailing-Stop Trend
tags:
  - backtest
  - trend
status: active
updated: 2026-11-14
---

# Theory 2 Trailing-Stop Trend

The user's own discretionary style written as fixed rules: entries on candle signs, volume, RSI and moving averages,
followed on the 1h chart, with a 7% stop that trails the price ("pra btc eth 7%"), with and without an 8-hour cycle.
**No configuration passes.**

1. **Research question.** Do these entries plus a 7% trailing stop beat random entries with the same exit, the same
   number of trades and the same long share, on both BTC and ETH, in both halves of 2020–2026-06?
2. **Hypotheses.** H1, written into `ncm/tendencia.py` before the first run (not in a separate commit). A configuration
   passes only if, **on BTC and on ETH**:
   - its total beats at least 95% of 100 random-entry portfolios;
   - it is positive in 2020–22 and in 2023–26 H1;
   - the Deflated Sharpe is above 0.95.
3. **Dataset and period.** Binance USDT-M perpetual 1h klines and funding, BTCUSDT and ETHUSDT, 2020-01..2026-06
   (56,208 hours each). Indicators warm up for 31 days. Jul–out 2026 not read.
4. **Data-quality audit.** The same archives as [[Funding Carry Phase 1–2 Rotation]] (checksum-verified, gaps
   reported).
5. **Experimental configuration.**
   - Entries (sell = mirror):
     - E1 averages: close above MA200 and MA20 crossing above MA50;
     - E2 candle + volume: close > MA20 > MA50, a bull candle closing in its top quarter, volume above 2x its 20-hour
       mean, RSI14 between 50 and 70;
     - E3 RSI: close above MA200 and RSI14 crossing up through 30.
   - Exits: X1 a 7% trailing stop from the best price since entry; X2 the same plus an 8-hour limit.
   - Modes: long-only; long and short. 1x, fully reinvested, one position at a time.
   - The signal is taken at the close of bar i and filled at the open of bar i+1. If a bar opens beyond the stop, the
     exit is at that open (gap). A touch inside the bar exits at the stop.
   - 12 configurations per symbol. A selftest covers the trailing logic, gaps, the 8-hour limit, shorts, funding and RSI.
6. **Baselines.** Buy and hold: BTC +526%, ETH +772%. Random entries: 100 draws per configuration. T-bill +20%.
7. **Execution costs.** Perp taker 0.06% per leg, plus the funding paid or received while a position is open.
8. **Results.** Total return, max drawdown, and the share of random portfolios beaten:

   | Configuration | BTC total | BTC DD | BTC vs random | ETH total | ETH DD | ETH vs random |
   |---|---|---|---|---|---|---|
   | E1 · X1 · long | +37% | −54% | 67% | +48% | −55% | 61% |
   | E1 · X1 · long+short | −36% | −73% | 55% | −65% | −84% | 39% |
   | E1 · X2 · long | −41% | −48% | 35% | **+59%** | −30% | **98%** |
   | E1 · X2 · long+short | −74% | −75% | 22% | −24% | −63% | 93% |
   | E2 · X1 · long | +24% | −62% | 69% | +69% | −63% | 59% |
   | E2 · X1 · long+short | +14% | −72% | 72% | +49% | −77% | 69% |
   | E2 · X2 · long | −23% | −30% | 66% | **+32%** | −23% | **100%** |
   | E2 · X2 · long+short | −40% | −47% | 76% | +26% | −40% | 97% |
   | E3 · X1 · long | +4% | −41% | 42% | +1% | −40% | 29% |
   | E3 · X1 · long+short | +40% | −49% | 64% | −24% | −63% | 34% |
   | E3 · X2 · long | −18% | −20% | 36% | −21% | −23% | 22% |
   | E3 · X2 · long+short | −33% | −37% | 15% | −45% | −47% | 9% |

   - Win rate is 34–49% everywhere. With X1 the average win is about twice the average loss (+7% to +9% vs about −4%),
     the shape the user described. It still does not pay after costs and drawdowns.
   - Raw: `~/.local/share/eos-ncm/diag-kl/metricas-tendencia.json`; log `logs/teoria2-tendencia.log`.
9. **Statistical uncertainty.**
   - Of the 24 runs, the best DSR is 0.40 (ETH E1·X2·long); every other run is lower. None comes near 0.95.
   - The random controls are wide: for X1 their 95th percentile is +100% to +400%, so a 7% trailing stop alone
     produces large lucky and unlucky paths. Beating the median says little.
   - The four ETH runs above 90% of the random draws are all X2, the 8-hour cycle. Random entries with an 8-hour cap
     bleed costs (median −29% to −70%), so beating them is easier than making money. E2·X2·long made +32% in 6.5 years,
     against the T-bill's +20% with far less risk, and lost 15% in 2026 H1.
10. **Failure analysis.**
    - **No configuration passes on both symbols.** None passes even on BTC alone.
    - **Every configuration loses to buy and hold by a wide margin** (best: +69% vs +772% on ETH).
    - Adding shorts hurts in 9 of 12 cases: in a market that rose 5–8x, the short side mostly pays stops and funding.
    - The 8-hour cycle (X2) cuts drawdowns and is the only exit that beats random entries on ETH, but the same rules
      lose money on BTC (−23% to −74%). An edge that appears on one of two highly correlated coins is most likely chance.
11. **Limitations.**
    - A discretionary trader reads the chart in context and across timeframes. These fixed rules are one translation;
      another translation could differ. That is also why a discretionary record cannot be backtested as it is.
    - Leverage was not tested. At 1x the drawdowns are already −20% to −84%. Leverage scales them up and adds
      liquidation; it does not change the sign of an edge.
    - Single position, 1h bars, no slippage beyond the gap rule.
12. **Decision classification.**
    - H1: **REJECTED** for all 12 configurations.
    - "A 7% trailing stop lets profits run (average win about 2x the average loss)": **SUPPORTED**. It is not enough:
      the win rate (34–40%) and costs cancel it.
    - "E2·X2 long has an edge on ETH": **INCONCLUSIVE**. It beats random on ETH, fails on BTC, and its DSR is 0.27.
13. **Conclusion and next step.**
    - The user's trailing-stop style, as fixed rules on BTC/ETH 1h, does not beat chance after costs and loses heavily to
      holding the coin. This matches the literature on retail short-term trading (Chague, De-Losso & Giovannetti,
      "Day Trading for a Living?"; Barber, Lee, Liu & Odean 2014).
    - Not worth more variants on these rules. The only live item in the research line is the [[Funding Carry Regime]]
      paper monitor.

See also: [[Theory 1 Funding Carry]], [[Theory 3 Volatility-Managed Exposure]], [[Funding Carry Regime]].
