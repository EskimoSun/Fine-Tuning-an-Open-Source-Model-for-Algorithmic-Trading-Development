# Qwen3.5-9B step-243 checkpoint (training-data-v3 LoRA): held-out 100

- Model: Together `ml_Chm92tT5XK8Sbs1GszzED` =
  `jared-309b/Qwen3.5-9B-qwen3.5-9b-samples_fixes_FAQs_conversation_stubs-lora-0d1eae1a-243`
  (merged checkpoint at step 243, job ft-82a21911-38c9, trained on training-data-v3).
- Served on a temporary dedicated endpoint `jared-309b/qwen35-9b-v3-ckpt243-eval`
  (1x H100-80GB, config `cr_ChQj2BaZDEVXPzbS3ZeWU`, endpoint `ep_ChmrUvmyCRnQncDkPv47h`).
  Created 2026-12-07 05:59:22 UTC, ready 06:12:23, generation 06:12:24–06:20:24,
  deployment and endpoint deleted 06:21 (confirmed gone from `endpoints ls`). About 22 min in total.
- Settings: prompts `data/prompts_100.jsonl`, system prompt v1, temperature 0,
  max_tokens 8192, thinking disabled, no repair, no judge (`--skip-judge`).
- Code: f6425ac (same as the step-230 run). Fresh run folder.
  Sheet: `src/QC_Eval_qwen_tuned_9b_v3data_ckpt243_2026_12_07.xlsx`;
  comparison: `comparison_ckpt243v3_vs_ckpt230_vs_final.xlsx` (this folder).

## Outcome counts (QC compile + backtest)

| Run | Clean | Runtime err | Compile err | No code | Timeout |
|---|---|---|---|---|---|
| **9B step 243, v3 data (this run)** | **26** | **71** | **3** | **0** | **0** |
| 9B step 230, stubs job | 12 | 82 | 6 | 0 | 0 |
| 9B final | 14 | 81 | 5 | 0 | 0 |

One record (monthly-roc v05) was saved as an infrastructure error: the local log fetch failed
after QC finished. QC's own backtest status is "Completed.", so it counts as clean. This is the
same rule used for step 159. The analysis script now accepts the trailing period.

## Clean per template (243 / 230 / final)

| Template | 243 | 230 | final |
|---|---|---|---|
| equity-rsi-overbought-oversold | **8** | 0 | 0 |
| equity-bollinger-mean-reversion | **5** | 0 | 0 |
| equity-atr-volatility-stop | **5** | 0 | 0 |
| equity-monthly-roc-rotation | 3 | 3 | 2 |
| equity-opening-range-breakout | 2 | 4 | 0 |
| equity-sixty-forty-portfolio | 2 | 4 | 8 |
| equity-momentum-cross-sectional-decile | 1 | 1 | 1 |
| equity-pairs-trading-cointegration | 0 | 0 | 0 |
| futures | 0 | 0 | 1 |
| option-iron-condor-spy | 0 | 0 | 2 |
| **rsi/bb/atr total (of 30)** | **18** | **0** | **0** |

## Error analysis (same script as the step-230 report)

| Metric | 243 | 230 | final |
|---|---|---|---|
| Outputs passing `Resolution.X` positionally to `self.rsi/bb/atr` | **0** | 22 | 27 |
| QC "dynamically access a method that does not exist", any | 9 | 29 | 32 |
| ... of which in `self.rsi/bb/atr` | 2 (bb) | 19 | 25 |
| Invented API failures ("not defined" + "has no attribute") | 50 (22+28) | 47 | 46 |
| Runaway outputs (≥25k chars) | 0 | 2 | 0 |
| Truncated outputs (unclosed code fence) | 2 | 2 | 0 |

1. **The target bug is gone.** No output passes Resolution positionally to rsi/bb/atr,
   and rsi/bb/atr go from 0/30 to 18/30 clean. Of the 12 that still fail: 3 atr runs hit
   QC's "SPY wasn't found in the TradeBars object" (the model reads `data[...]` without checking first),
   2 bb runs call `self.bb(20, 2, resolution=...)` *without the symbol* (a new form of
   wrong signature), 1 builds `BollingerBands(...)` with the wrong argument order, 1 invents
   `PriceType`, 1 compares to None, 2 hit other runtime errors, and 1 (rsi v03) repeats
   itself until it is cut off.
2. **Invented APIs: no change** (50 vs 47/46). 17 of them are invented class names used in
   type hints or base classes, which fail at import time: `EODHDUniverse`, `Fund`, `ETFUniverse`,
   `QuiverQuantitativeModelUniverse`, `PairTradingSignal`, `FuturesSymbol`, `InterestRate`,
   and others. This is now the main failure mode.
3. **Repetition:** 2 outputs repeat until they are cut off (rsi v03 at 14.6k chars,
   iron-condor v07 at 24.9k). The ≥25k-char rule misses both, so it reads 0. Counting
   unclosed code fences gives 2, the same as step 230.
4. **Gained/lost:** vs step 230, +24 clean / −10; vs final, +24 / −12. The losses are mostly
   60/40 (8 → 2 vs final). 60/40 failures are float division by zero in the rebalance,
   invented portfolio attributes (`.key`, `.value`, `PortfolioTarget.weight`) and invented
   universe classes. Opening-range drops from 4 (step 230) to 2. Iron condor and futures are
   still 0.

## Takeaway

Step 243 trained on the v3 data reaches 26/100, about double step 230 (12) and the final 9B
(14). Almost all of the gain comes from rsi/bb/atr (0 → 18/30), where the v3 data fixed the
positional-Resolution bug. Invented APIs (~50) are unchanged and are now the largest
error class. 60/40, iron condor and futures got worse or stayed at 0. The next things to
look at are: training examples that cover the invented-class failures (universe selection,
futures/option contracts, portfolio attributes), a guard for `data[...]` access in the atr
template, and the later checkpoint (step 486) of the same job.
