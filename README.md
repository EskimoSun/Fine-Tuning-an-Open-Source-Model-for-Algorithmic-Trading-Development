# Fine-Tuning an Open-Source Model for Algorithmic Trading Development

Columbia DSI capstone p037 (IEOR 4511, Fall 2026), sponsored by QuantConnect.

## Project overview

QuantConnect wants a model that turns a plain-English trading strategy into a working
LEAN Python algorithm in one shot. We fine-tuned a small open-source model, Qwen3.5 9B,
with LoRA on Together AI. We built a 100-prompt held-out benchmark that scores each
answer by compiling it and running it as a backtest on QuantConnect.

## Results

Same 100 held-out prompts for every model. One generation per prompt, temperature 0.

| Model | Clean backtests | Runtime errors | Compile errors | No code | Run folder |
|---|---:|---:|---:|---:|---|
| Base Qwen3.5 9B (untuned) | 0 | 49 | 5 | 45 | `src/runs/qwen_base_9b_2026_11_14/` |
| Tuned 4B | 13 | 83 | 0 | 4 | `src/runs/qwen_tuned_4b_2026_11_12/` |
| First tuned 9B | 15 | 80 | 5 | 0 | `src/runs/qwen_tuned_9b_2026_11_14/` |
| **Tuned 9B on v3 data (checkpoint 243)** | **26** | **71** | **3** | **0** | `src/runs/qwen_tuned_9b_v3data_ckpt243_2026_12_07/` |

A **clean backtest** means the algorithm compiled and the QuantConnect backtest finished
with no error. It does not mean the strategy is profitable, or that it placed a trade.

The base 9B run also had 1 QuantConnect timeout, which is an infrastructure error, not a
model error. "Compile errors" includes Python syntax errors.

### What the v3 data changed

The first tuned 9B models failed almost every RSI, Bollinger Band and ATR prompt. They
wrote calls like `self.rsi(sym, 14, Resolution.HOUR)`, which put the resolution in the
moving-average-type slot. The v3 training data fixed this:

- Rewrote 338 indicator calls to pass optional arguments by keyword, for example
  `resolution=Resolution.DAILY`.
- Fixed 7 wrong `bb` calls.
- Added 66 new examples from 6 new rsi/bb/atr algorithms, each tested on QuantConnect.
- Added stub-derived API records and LEAN API repair records.

Result: rsi/bb/atr prompts went from 0 of 30 clean (earlier 9B checkpoints) to 18 of 30.
Details are in `src/finetune/out_v3/README.md` and
`src/runs/qwen_tuned_9b_v3data_ckpt243_2026_12_07/summary.md`.

### Training set

The v3 training file has 1,943 samples (`src/finetune/out_v3/train.jsonl`), plus a
100-row validation file.

| Source | Rows |
|---|---:|
| QC templates, handwritten prompts, template descriptions and FAQ | 1,262 |
| New rsi/bb/atr templates (6 × 11) | 66 |
| Multi-turn repair conversations | 6 |
| Stub records (API signatures and usage) | 569 |
| Repair records (LEAN API reference only) | 40 |

Each LoRA run cost about $6 on Together AI.

## Repo structure

```
src/
  qc_eval/      Evaluation harness: generate code, compile and backtest on QC, optional judge, Excel sheet
  data/         Benchmark prompts, test templates, training templates, training prompts, QC FAQ
  finetune/     Training data builders, Together AI fine-tuning script, built datasets
  runs/         Saved model outputs and QC results, one folder per evaluation run
  analysis/     Error taxonomy across the base 9B, tuned 4B and tuned 9B runs
  eval_results/ Early October snapshots (27B baseline on Groq, prompt-engineering tests)
  repairs/      Three hand-repaired base-model outputs, scored as a separate model
misc/           Legacy files not used by the main code
```

More detail on each folder:

- **`src/qc_eval/`**: the evaluation pipeline. `pipeline.py` runs the end-to-end eval.
  `qc_client.py` talks to the QuantConnect API. `static_checks.py` and
  `error_classifier.py` tag errors. `score.py` does detailed scoring and behavior
  comparison against the reference templates (see `src/SCORING.md`).
- **`src/data/`**:
  - `prompts_100.jsonl`: the 100 held-out benchmark prompts.
  - `templates/`: the 10 test templates. These are test-only and are never trained on.
  - `train_templates/`: QuantConnect project templates used for training.
  - `train_prompts.jsonl` and `train_prompts_src.txt`: 870 training prompts (87 templates × 10).
  - `qc_faq_writing_algorithms.md`: the QuantConnect Writing Algorithms FAQ.
  - `conversations.jsonl`: multi-turn repair conversations.
  - `build_prompts.py`, `build_train_prompts.py`, `validate_train_prompts.py`: prompt builders and checks.
- **`src/finetune/`**:
  - `validate_qc.py`: checks that each training template still backtests on QC.
  - `build_dataset.py`: builds train/val JSONL with a leakage guard against the test set.
  - `build_stub_records.py`: builds API records from the `quantconnect-stubs` package.
  - `build_repair_records.py`: builds repair and API-reference records from the error taxonomy.
  - `kw_resolution.py` and `build_v3.py`: the v3 keyword rewrite and v3 build.
  - `together_finetune.py`: starts LoRA jobs and deploys endpoints on Together AI.
  - `out/`: v1/v2 data files. `out_v3/`: the v3 upload files used for the best model.
- **`src/runs/`**: one JSON file per prompt with the model output and QC result. The v3
  folder also has `summary.md` and a comparison sheet. `qwen_tuned_9b_insample_2026_11_18/`
  is an in-sample check on 87 training-template prompts (81 of 87 completed).
- **`src/QC_Eval_Prompt_Error_Sheet.xlsx`**: the shared results workbook.

## How to run

All commands run from `src/`.

### Setup

There is no requirements file. The scripts use these packages:

```bash
cd src
python -m venv .venv
source .venv/bin/activate
pip install requests openpyxl together quantconnect-stubs
```

`together` is only needed for fine-tuning. `quantconnect-stubs` is only needed for
`build_stub_records.py`.

### Environment variables

The code loads a `.env` file from the **repo root** (`qc_eval/config.py`). It is
gitignored. Never commit real keys.

```bash
# QuantConnect (compile and backtest)
QC_USER_ID=your-qc-user-id
QC_API_TOKEN=your-qc-api-token
# QC_ORG_ID=optional

# Together AI (fine-tuning and serving the model)
TOGETHER_API_KEY=your-together-key
QWEN_BASE_URL=https://api.together.xyz/v1
QWEN_API_KEY=your-together-key
QWEN_BASE_MODEL=Qwen/Qwen3.5-9B
QWEN_TUNED_MODEL=your-endpoint-model-name
QWEN_DISABLE_THINKING=1

# Optional: only for the Claude fidelity judge
# ANTHROPIC_API_KEY=...
# FABLE_MODEL=...
```

### 1. Build the training data

```bash
# Optional: regenerate and check the 870 training prompts
python data/build_train_prompts.py
python data/validate_train_prompts.py

# Check each training template still backtests on QC (reuses one QC project)
python -m finetune.validate_qc

# API stub records and repair records
python -m finetune.build_stub_records
python -m finetune.build_repair_records

# Build the v3 files (writes to out/ at the repo root)
python -m finetune.build_v3
```

The committed v3 files are already in `src/finetune/out_v3/`, so you can skip this
step and use them directly. `build_dataset.py` (called by `build_v3.py`) drops any
training prompt or code that is too similar to the test set.

### 2. Fine-tune on Together AI

This is an example command, not the exact one used for checkpoint 243. The v3 job
settings (LoRA r=32, alpha=64, 1 epoch, 4 checkpoints) are in
`src/finetune/out_v3/README.md`.

```bash
python -m finetune.together_finetune start --model Qwen/Qwen3.5-9B \
  --train finetune/out_v3/train.jsonl --val finetune/out_v3/val.jsonl --epochs 1
python -m finetune.together_finetune status
```

> **Note:** the `status`, `deploy` and `undeploy` commands currently crash on main with a
> RecursionError. Use the Together AI dashboard for these steps until it is fixed.

The script's defaults are Qwen/Qwen3.5-4B, 3 epochs and learning rate 1e-4. It saves job
ids to `finetune/jobs.json` on your machine.

### 3. Evaluate on the 100 held-out prompts

Together AI has no serverless LoRA inference, so you need a dedicated endpoint. It is
billed per minute. Undeploy as soon as the eval finishes.

```bash
python -m finetune.together_finetune deploy
QWEN_TUNED_MODEL=<endpoint model name> QWEN_DISABLE_THINKING=1 \
  python -m qc_eval.pipeline --models qwen_tuned --skip-judge --run-name <your_run_name>
python -m finetune.together_finetune undeploy
```

Useful flags for `qc_eval.pipeline`:

- `--limit 5`: smoke test on the first 5 prompts.
- `--prompt-id <id>`: run one prompt (repeatable).
- `--run-name <name>`: save to `runs/<name>/` and write `QC_Eval_<name>.xlsx`.
- `--prompts <file>`: use a different prompt file (needs `--run-name`).
- `--mock --no-qc`: offline test of the plumbing.

Generations are cached, so reruns reuse the same outputs unless you pass `--regenerate`.

To rebuild the error taxonomy: `python analysis/build_error_taxonomy.py`.

## Benchmark

- 100 held-out prompts in `src/data/prompts_100.jsonl`.
- 10 QuantConnect project templates × 10 prompts each.
- 9 of the 10 prompts per template are a grid: 3 user segments (individual, startup,
  institutional) × 3 specificity levels (vague, precise, over-specified).
- The 10th prompt is a ceiling prompt: a near-pseudocode description of the template.
- The 10 templates are: ATR volatility stop, Bollinger mean reversion, cross-sectional
  momentum, monthly ROC rotation, opening range breakout, pairs trading, RSI
  overbought/oversold, 60/40 portfolio, futures, and an SPY iron condor (options).
- Each answer is compiled and backtested on QuantConnect. The main metric is the number
  of clean backtests out of 100.
- The test templates are never used for training. The training builder also drops
  prompts and code that are too similar to the test set.

## Known limitations

- **Invented APIs.** The model makes up LEAN methods, attributes and classes. These were
  62% of runtime errors in the tuned 4B and first tuned 9B runs (101 of 163, see
  `src/analysis/error_taxonomy.md`). In the v3 run, 50 of 71 runtime errors were
  "not defined" or "has no attribute" errors.
- **No options or futures coverage.** The options (iron condor) and futures templates
  were 0 of 10 for the tuned 4B, the first tuned 9B, and the v3 run.
- **QuantConnect limit of 100 projects a day.** This slows down every evaluation run.
- **Overfitting.** Validation loss rose at later checkpoints, so results use the
  best-validation checkpoint.
- **Clean does not mean correct.** Some clean backtests never placed a trade (8 of 26 in
  the v3 run). Prompt fidelity was not scored for the final runs (`--skip-judge`).
- **One sample per prompt.** Each run is one generation at temperature 0, so there are
  no confidence intervals.

## Next steps for a future team

- Reach at least 40% clean backtests on the held-out prompts (26% now).
- Cut invented-API errors by about half.
- Build benchmark v2 with behavior checks. In the v3 run, 8 of the 26 clean backtests
  never placed a trade.
- Train on more stub records, API coverage algorithms, and repair conversations,
  especially for options, futures, and the APIs the model still invents.

## Team

David Sun, Yi-Ting Chen, Ruyue Zhang, Xiaozhe Shao, Annika Gupta, and Aaditya Pai.

## Acknowledgments

Thanks to Jared Broad and Martin Molinero at QuantConnect, and Professor Michael Robbins.

QuantConnect project templates in `src/data/templates/` and `src/data/train_templates/`
come from [QuantConnect/Documentation](https://github.com/QuantConnect/Documentation)
under the Apache 2.0 license.
