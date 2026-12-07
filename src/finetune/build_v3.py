"""Build the v3 upload files (keyword indicator arguments + new rsi/bb/atr examples).

    cd src && python -m finetune.build_v3            # -> ../out/{train,val,train_plus_test_repairs}.jsonl, manifest.json

v2 (train-12-05-2026.jsonl, 1837 rows) = finetune/out/train.jsonl (1262) + data/conversations.jsonl (6)
+ finetune/out/stub_records_upload.jsonl (569); val = finetune/out/val.jsonl (100).

v3 = build_dataset --require-qc (templates now rewritten to keyword arguments, plus 6 new
rsi/bb/atr templates) + conversations + stub records + LEAN-API repair records, every trained
assistant turn passed through kw_resolution.rewrite. Repair records cut from model outputs on the
100 test prompts go only into train_plus_test_repairs.jsonl (see README).
"""
import json
import random
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from finetune.build_dataset import ROOT, OUT, main as build_dataset
from finetune.kw_resolution import count_calls, count_positional, rewrite

DEST = ROOT.parent / "out"
GIT_REF = "f6425ac"  # commit the 12-05 upload was built from
NEW_TEMPLATES = ["equity-rsi2-pullback-trend", "equity-rsi-sector-momentum", "equity-bollinger-squeeze-breakout",
                 "crypto-bollinger-rsi-reversal", "equity-atr-position-sizing-trend", "forex-atr-breakout-stop"]


def read_jsonl(path):
    return [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]


def git_jsonl(relpath):
    text = subprocess.run(["git", "show", "{}:src/{}".format(GIT_REF, relpath)], cwd=ROOT, check=True,
                          capture_output=True, text=True).stdout
    return [json.loads(l) for l in text.splitlines() if l.strip()]


def trained_turns(rec):
    return [m for m in rec["messages"] if m["role"] == "assistant" and m.get("weight", 1) != 0]


def stats(records):
    text = "\n".join(m["content"] for r in records for m in trained_turns(r))
    calls = count_calls(text)
    return {"rows": len(records), "positional_resolution_calls": count_positional(text),
            "positional_resolution_in_rsi_bb_atr": count_positional(text, ("rsi", "bb", "atr")),
            "self_rsi_calls": calls["rsi"], "self_bb_calls": calls["bb"], "self_atr_calls": calls["atr"]}


def rewrite_records(records):
    n = 0
    for r in records:
        for m in trained_turns(r):
            new, changes, skipped = rewrite(m["content"])
            assert not skipped, skipped
            n += len(changes)
            m["content"] = new
    return n


def messages_only(records):
    return [{"messages": r["messages"]} for r in records]


def write_jsonl(path, records):
    with open(path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def main():
    # v2 baseline exactly as uploaded on 12-05
    v2_train = git_jsonl("finetune/out/train.jsonl") + git_jsonl("data/conversations.jsonl") + \
        git_jsonl("finetune/out/stub_records_upload.jsonl")
    v2_val = git_jsonl("finetune/out/val.jsonl")
    assert len(v2_train) == 1837 and len(v2_val) == 100

    with tempfile.TemporaryDirectory() as tmp:
        manifest_ds = build_dataset(["--require-qc", "--out", tmp])
        templates = read_jsonl(Path(tmp) / "train.jsonl")
        val = read_jsonl(Path(tmp) / "val.jsonl")
    new_rows = [r for r in templates if any(t in r["messages"][-1]["content"] for t in (
        "EquityRsi2PullbackTrendAlgorithm", "EquityRsiSectorMomentumAlgorithm", "EquityBollingerSqueezeBreakoutAlgorithm",
        "CryptoBollingerRsiReversalAlgorithm", "EquityAtrPositionSizingTrendAlgorithm", "ForexAtrBreakoutStopAlgorithm"))]

    conversations = read_jsonl(ROOT / "data" / "conversations.jsonl")
    stubs = read_jsonl(OUT / "stub_records_upload.jsonl")
    repairs = read_jsonl(OUT / "repair_records.jsonl")
    lean_repairs = [r for r in repairs if r["source"] == "LEAN API"]
    test_repairs = [r for r in repairs if r["source"] != "LEAN API"]

    # Templates and FAQ were rewritten in the source files; count those edits on the v2 rows.
    v2_templates = git_jsonl("finetune/out/train.jsonl") + git_jsonl("finetune/out/val.jsonl")  # fresh copies
    assert rewrite_records(templates) + rewrite_records(val) == 0, "sources not rewritten"
    rewritten = {"templates_and_faq_train_plus_val": rewrite_records(v2_templates),
                 "conversations": rewrite_records(conversations), "stub_records": rewrite_records(stubs),
                 "repair_records": rewrite_records(lean_repairs) + rewrite_records(test_repairs)}

    train = templates + conversations + stubs + messages_only(lean_repairs)
    train_plus = train + messages_only(test_repairs)
    rng = random.Random(20261206)
    rng.shuffle(train)
    rng = random.Random(20261206)
    rng.shuffle(train_plus)

    DEST.mkdir(parents=True, exist_ok=True)
    write_jsonl(DEST / "train.jsonl", train)
    write_jsonl(DEST / "val.jsonl", val)
    write_jsonl(DEST / "train_plus_test_repairs.jsonl", train_plus)

    by_source = Counter()
    by_source["templates (QC templates + handwritten prompts + descriptions + FAQ), excl. new"] = len(templates) - len(new_rows)
    by_source["new rsi/bb/atr templates (6 x 11)"] = len(new_rows)
    by_source["conversations"] = len(conversations)
    by_source["stub_records"] = len(stubs)
    by_source["repair_records LEAN API (signature/derivatives)"] = len(lean_repairs)
    manifest = {
        "built_from": "FT-data-v3 worktree, base commit " + GIT_REF,
        "train_rows": len(train), "val_rows": len(val), "train_plus_test_repairs_rows": len(train_plus),
        "train_by_source": dict(by_source),
        "test_derived_repairs_only_in_train_plus_test_repairs": len(test_repairs),
        "calls_rewritten_to_keywords": rewritten,
        "new_templates": NEW_TEMPLATES,
        "before_v2_12_05": {"train": stats(v2_train), "val": stats(v2_val)},
        "after_v3": {"train": stats(train), "val": stats(val), "train_plus_test_repairs": stats(train_plus)},
        "build_dataset": {k: manifest_ds[k] for k in ("skipped_not_qc_passed", "max_prompt_sim_kept",
                                                       "max_code_sim_kept", "dropped_for_similarity", "val_templates")},
    }
    (DEST / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False))
    print(json.dumps({k: manifest[k] for k in ("train_rows", "val_rows", "train_by_source", "before_v2_12_05", "after_v3")}, indent=1))


if __name__ == "__main__":
    main()
