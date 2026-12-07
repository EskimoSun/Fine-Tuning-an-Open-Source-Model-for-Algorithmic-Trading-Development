# Training data v3 (2026-12-06)

Upload-ready Together chat files, committed in `src/finetune/out_v3/`. They use the same format as `train-12-05-2026.jsonl` / `val-12-05-2026.jsonl`.

| File | Rows | Use |
|---|---|---|
| `train.jsonl` | 1943 | **training file (recommended)** |
| `val.jsonl` | 100 | validation file (same 100 rows as 12-05, with keyword rewrites) |
| `train_plus_test_repairs.jsonl` | 1996 | **not in git, local only** (`out/` of the build worktree): `train.jsonl` + 53 repair records cut from model outputs on the 100 test prompts (see below) |
| `manifest.json` | | counts per source, before/after stats |

## Why

On the held-out test, the tuned 9B models fail almost every RSI / Bollinger / ATR prompt
(step 230 of ft-f60e9d53-c02a: 0 of 30 clean). The typical error is
`self.rsi(sym, 14, Resolution.HOUR)`. For rsi/bb/atr the third (or fourth) slot is a
MovingAverageType, so QC raises "method does not exist". The 12-05 training data had
303 helper calls that pass `Resolution` positionally, e.g. `self.ema(sym, 10, Resolution.DAILY)`.
That form is valid for ema/roc, so the model learned it. The same data had only 3 `self.rsi(` calls.

## What changed vs 12-05

1. **Every indicator-helper call passes its optional arguments by keyword**: 338 calls rewritten
   (312 templates/FAQ, 5 stub records, 21 repair records; conversations had none).
   Example: `self.atr(s, 14, MovingAverageType.SIMPLE, Resolution.DAILY)` →
   `self.atr(s, 14, type=MovingAverageType.SIMPLE, resolution=Resolution.DAILY)`.
   Keyword names are taken from quantconnect-stubs 18273 (note: atr/macd call it `type`, rsi/bb/cci
   `moving_average_type`). Only `name=` prefixes were inserted, so the code means the same thing.
   All 19 rewritten QC templates were re-backtested on QC: 19/19 completed.
   Positional-Resolution calls in trained turns: **303 → 0** (rsi/bb/atr: 23 → 0).
2. **66 new examples** from 6 new QC-validated algorithms. Each has 10 prompts in the existing persona grid
   (individual / startup / institutional × vague / precise / over-specified, plus a reference prompt)
   and one description prompt:
   RSI(2) pullback with 200-SMA filter (SPY), weekly RSI sector rotation (9 SPDR ETFs),
   Bollinger squeeze breakout (IWM), Bollinger+RSI reversal (BTCUSD, Coinbase),
   ATR position sizing with an EMA trend filter (QQQ/GLD/TLT), ATR breakout with a trailing stop (EURUSD, OANDA).
   All 6 backtest on QC with trades (14–225 orders). Leakage vs the 10 test templates:
   max prompt similarity 0.40 (limit 0.6), max code similarity 0.37 (limit 0.8).
   `self.rsi/bb/atr` calls in train: 3/13/36 → 38/37/60.
3. **40 repair records added** (signature / derivatives API reference records, source "LEAN API"),
   with 12 calls rewritten to keywords, including one `rsi` and one `atr`. Of the 7 positional
   rsi/bb/atr calls in all 93 repair records, the 5 `bb` calls are in the test-derived records described below.
   Those are rewritten too, but they ship only in the optional file.
4. Rows are shuffled with a fixed seed (20261206), so each mid-epoch checkpoint has seen a mix of all sources.

Not included in `train.jsonl`: 53 repair records whose broken snippet comes from tuned-model outputs on
the **100 held-out test prompts**. Training on them leaks test information, even though their prompt
similarity is low (≤ 0.21). They are only in `train_plus_test_repairs.jsonl`, which is deliberately not committed to the repo (it exists only locally in the build's `out/` folder). Use that file only if the
team accepts that.

## Composition of `train.jsonl` (1943)

| Source | Rows |
|---|---|
| QC templates + handwritten prompts + descriptions + FAQ (as 12-05, keyword-rewritten) | 1262 |
| New rsi/bb/atr templates (6 × 11) | 66 |
| Conversations (multi-turn repair, weights kept) | 6 |
| Stub records (API signatures/usage) | 569 |
| Repair records, LEAN API reference only | 40 |

## Recommended training config (not started)

Same hyperparameters as ft-f60e9d53-c02a, but **1 epoch** and **4 checkpoints**:

| Parameter | Value |
|---|---|
| model | `Qwen/Qwen3.5-9B` |
| method | SFT, LoRA r=32, alpha=64, dropout=0.05, all-linear, train_on_inputs=false |
| learning rate | 1e-4, cosine, min_lr_ratio 0.1, warmup_ratio 0.05 |
| batch size | 8 |
| max_grad_norm / weight_decay | 1 / 0 |
| max_seq_length | 4096, packing off |
| n_epochs | **1** (≈ 243 steps) |
| n_checkpoints | **4** (about every 61 steps) |
| n_evals | 8, validation file `val.jsonl` |
| seed | 42 |

The previous job's step 230 (end of epoch 1) scored about the same as its later checkpoints. With 4
checkpoints in one epoch we can test whether an earlier checkpoint is better, using the same 100-prompt
held-out eval.

## Rebuild

From the repo root: `cd src && python -m finetune.build_v3`. The script writes to `out/` at the repo root (gitignored by convention);
the committed copies of `train.jsonl`, `val.jsonl`, `manifest.json` and this README live in `src/finetune/out_v3/`.
Rewrite logic: `src/finetune/kw_resolution.py`. Build script: `src/finetune/build_v3.py`.
QC results: `src/finetune/qc_validation.json`.
