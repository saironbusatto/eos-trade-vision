---
title: Theory 2b Momentum
aliases:
  - Theory 2b Momentum
tags:
  - backtest
  - momentum
status: active
updated: 2026-11-14
---

# Theory 2b Momentum

The academic momentum that the [[Backtest Research Handoff 2026-11-09]] listed as theory 2, tested after
[[Theory 2 Trailing-Stop Trend]]. **The registered criterion is not met, but 28-day time-series momentum on BTC and
ETH is the strongest result of the research line so far: it fails only the Deflated Sharpe test.**

1. **Research question.** Does weekly momentum, either per coin or across coins, beat holding (risk-adjusted) after
   costs and funding?
2. **Hypotheses.** Registered in the `ncm/momentum.py` docstring and committed before running (`c76c965`).
   Sharpe here is the weekly Sharpe of the excess over the T-bill, annualized.
   - M1 passes if, on BTC **and** ETH:
     - its Sharpe is above spot buy and hold in 2021–23 and in 2024–26 H1;
     - it beats 95% of 100 random long/flat (or long/short) series with the same share of long weeks;
     - its DSR is above 0.95.
   - M2 passes if:
     - its Sharpe is above the equal-weight universe in both halves;
     - it beats 95% of 100 random 5-coin picks;
     - its DSR is above 0.95.
   - The DSR counts all 14 series as trials.
3. **Dataset and period.** The 30-symbol universe of [[Funding Carry Phase 1–2 Rotation]]: 1h perp and spot klines plus
   funding. Trading runs 2021-01-04..2026-06 (286 weeks); 2020 only warms up the signal. Jul–out 2026 not read.
4. **Data-quality audit.** As in the carry phases. Spot check: the first Monday's opens are BTC 33,054 and ETH 980,
   which match the market on 4 Jan 2021.
5. **Experimental configuration.**
   - Decision every Monday 00 UTC at the perp open, held for a week. 8 variants of a budget of 12.
   - M1 time-series momentum (Moskowitz, Ooi & Pedersen 2012), per coin: long 1x if the last L-day return is
     positive, otherwise cash at the T-bill ("caixa") or short 1x ("venda"); L in {7, 14, 28}.
   - M2 cross-sectional momentum (after Liu & Tsyvinski 2021): long, equal weight, the 5 coins with the highest L-day
     return among those trading; L in {7, 28}. Delisted coins stay at their last price.
   - Selftest covers costs, funding sign, flips, the top-5 pick and missing history.
6. **Baselines.** Spot buy and hold, BTC and ETH separately; for M2 the equal-weight universe; random controls.
7. **Execution costs.** 0.06% per unit of turnover. Funding is paid while long and received while short. Cash earns
   the previous day's T-bill.
8. **Results** (Sharpe: whole period, then 2021–23 / 2024–26 H1):

   | | Sharpe | Halves | Total | Max DD | vs random | DSR |
   |---|---|---|---|---|---|---|
   | BTC buy and hold | 0.41 | 0.41 / 0.43 | +81% | −75% | | |
   | **BTC M1 28d cash** | **0.91** | 1.09 / 0.65 | +473% | −30% | 99% | 0.61 |
   | **BTC M1 28d short** | **1.06** | 1.40 / 0.55 | +1179% | −41% | 100% | 0.74 |
   | BTC M1 7d cash | 0.35 | 0.29 / 0.47 | +65% | −58% | 82% | 0.15 |
   | BTC M1 14d cash | 0.15 | 0.04 / 0.35 | +9% | −57% | 53% | 0.07 |
   | ETH buy and hold | 0.45 | 0.73 / 0.05 | +61% | −77% | | |
   | **ETH M1 28d cash** | **0.80** | 0.87 / 0.70 | +513% | −53% | 98% | 0.50 |
   | **ETH M1 28d short** | **0.92** | 0.83 / 1.03 | +1009% | −66% | 98% | 0.61 |
   | ETH M1 7d cash | 0.66 | 0.89 / 0.35 | +294% | −40% | 95% | 0.37 |
   | ETH M1 14d cash | −0.01 | 0.26 / −0.43 | −52% | −78% | 28% | 0.03 |
   | Universe equal weight | 0.21 | 0.52 / −0.26 | −43% | −88% | | |
   | M2 top 5, 7d | 0.12 | 0.23 / −0.03 | −69% | −96% | 47% | 0.06 |
   | M2 top 5, 28d | −0.22 | 0.00 / −0.55 | −91% | −98% | 2% | 0.01 |

   The 14-day short variants are worse still (BTC −55%, ETH −94%). By year, BTC M1 28d cash against buy and hold:

   | | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 H1 |
   |---|---|---|---|---|---|---|
   | Buy and hold | +43% | −65% | +154% | +133% | −7% | −35% |
   | M1 28d cash | +87% | −22% | +139% | +57% | +8% | −4% |

   - M1 28d trades about 62 times in 286 weeks (BTC 63, ETH 61) and is long 52% of the weeks.
   - Funding paid while long adds up to 45% (BTC) and 54% (ETH) of the starting capital.
   - Raw: `~/.local/share/eos-ncm/diag-kl/metricas-momentum.json`; log `logs/momentum.log`.
9. **Statistical uncertainty.**
   - 286 weeks, about 62 position changes per coin. BTC and ETH are highly correlated, so the two coins are not two
     independent confirmations.
   - The DSR deflates by the spread of Sharpe across 14 trials. Because the trials range from −0.36 to +1.06, the
     bar is high, and 28d reaches 0.50–0.74.
   - **The result is not smooth in the lookback.** 7d is good on ETH, 14d is bad on both coins, and 28d is good on
     both. A real effect usually changes gradually with the lookback, so this pattern is a warning sign.
10. **Failure analysis.**
    - **H1 is not met.** Every M1 variant fails the DSR. M1 28d passes the other two conditions on both coins, and
      M1 7d cash passes them on ETH only.
    - **M2 fails clearly.** Buying last week's winners among the 30 large caps of 2020 lost 69–91%, worse than equal
      weight. In this universe, cross-sectional momentum as in Liu & Tsyvinski does not show up after 2021.
    - The gain of M1 28d comes from being out of the market (or short) in the big falls: 2022 (−22% vs −65%) and
      2025–26. It gives up part of the bull years (2024: +57% vs +133%).
11. **Limitations.**
    - The perp long pays funding. Holding spot for the long weeks (cash mode) would avoid that cost; this was not
      tested, because the registration says perp.
    - Weekly decision at one exact hour; no slippage beyond the 0.06%. Single 5.5-year sample with two big bear phases.
12. **Decision classification.**
    - H1 (M1 and M2): **NOT MET**.
    - "28-day time-series momentum on BTC/ETH beats buy and hold risk-adjusted": **PROMISING**. It beats B&H in both
      halves on both coins and beats 98–100% of random series. The DSR (0.50–0.74) and the non-monotone lookback keep
      it from SUPPORTED.
    - "Cross-sectional momentum works in the 2020 large-cap universe": **REJECTED**.
    - Variants used: 8 of 12.
13. **Conclusion and next step.**
    - This is the first rule in the research line that beats holding the coin risk-adjusted in both halves on both
      coins. It is not statistically confirmed.
    - Honest ways to add evidence without tuning:
      - spend the remaining 4 variants, registered before running, on the robustness of 28d: neighbours 21d and 35d,
        and spot execution for the long weeks;
      - add the 28d signal to the weekly paper monitor (it costs nothing);
      - the frozen test (jul–out 2026), once, with the user's explicit ok. Four months is about 17 weeks, too short to
        prove anything alone.
    - Nothing goes live with money on this result.

## Robustness of 28d (2026-11-14)

The last 4 variants of the budget, registered before running (`95c89aa`); `ncm/momentum.py --robustez`.
**28d is not robust. It is an isolated peak.**

| | BTC Sharpe | BTC halves | vs random | ETH Sharpe | ETH halves | vs random |
|---|---|---|---|---|---|---|
| Buy and hold | 0.41 | 0.41 / 0.43 | | 0.45 | 0.73 / 0.05 | |
| R1 21d cash | 0.32 | 0.15 / 0.62 | 76% | 0.42 | 0.46 / 0.38 | 83% |
| R2 35d cash | 0.46 | 0.29 / 0.75 | 91% | 0.63 | 0.47 / 0.89 | 92% |
| (28d cash, perp) | 0.91 | 1.09 / 0.65 | 99% | 0.80 | 0.87 / 0.70 | 98% |
| R3 28d cash, spot long | 1.08 | 1.28 / 0.78 | 100% | 0.94 | 1.06 / 0.78 | 100% |
| R4 28d short, spot long | 1.19 | 1.55 / 0.65 | 100% | 1.03 | 0.99 / 1.10 | 100% |

- The registered robustness test fails. R1 and R2 do not beat buy and hold in both halves on either coin, and they
  beat 76–92% of the random series, not 95%.
- Across 7, 14, 21, 28 and 35 days, only 28 stands out. A real trend effect should hold for neighbouring lookbacks.
  When one value stands out alone, the likely cause is the timing of a few big moves in this sample.
- Buying spot instead of the perp removes funding and raises the 28d Sharpe by 0.1–0.2, but the DSR is still
  0.56–0.77 with 22 trials. R3 and R4: **NOT PASSED**.
- Raw: `metricas-momentum-robustez.json`; log `logs/momentum-robustez.log`. Variants used: 12 of 12.

**Revised classification:**
- "28-day time-series momentum beats buy and hold" moves from PROMISING to **INCONCLUSIVE, likely chance**.
- Across 5 lookbacks the evidence is mixed. Weekly trend following roughly matches buy and hold risk-adjusted (Sharpe
  0.3–0.6 vs 0.4) with smaller drawdowns, but not reliably better.
- The budget is spent. Choosing 28d now and running it would be choosing the best of 12 after the fact.

See also: [[Theory 2 Trailing-Stop Trend]], [[Theory 3 Volatility-Managed Exposure]], [[Funding Carry Regime]].
