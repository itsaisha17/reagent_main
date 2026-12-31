"""Statistics and visualisations for the custom SQL execution-failure dataset.

Reads dataset/out/execution_dataset.jsonl and writes:
  * dataset/out/figures/category_distribution.png
  * dataset/out/figures/split_by_category.png
  * dataset/out/figures/error_class_distribution.png
  * dataset/out/figures/difficulty_by_category.png   (rows returned by the failing query)
  * dataset/out/figures/recovery_action_distribution.png
  * dataset/out/figures/execution_time_distribution.png
  * dataset/out/dataset_stats.json

Usage (from the ReAgent directory):
    python dataset/make_visuals.py
"""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_IN = ROOT / "dataset" / "out" / "execution_dataset.jsonl"
FIG_DIR = ROOT / "dataset" / "out" / "figures"
STATS = ROOT / "dataset" / "out" / "dataset_stats.json"

CATEGORY_ORDER = ["none", "syntax_error", "schema_error", "type_error",
                  "timeout", "logical_error", "incomplete_result"]
SPLIT_ORDER = ["train", "validation", "test"]


def _bar(counts: dict, order, title: str, xlabel: str, path: Path, color="#4c72b0"):
    labels = order or sorted(counts)
    vals = [counts.get(k, 0) for k in labels]
    fig, ax = plt.subplots(figsize=(9, 4.8))
    bars = ax.bar(labels, vals, color=color)
    ax.set_title(title)
    ax.set_ylabel("records")
    ax.set_xlabel(xlabel)
    ax.tick_params(axis="x", rotation=30)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v, str(v), ha="center", va="bottom", fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main(in_path: Path) -> None:
    records = [json.loads(line) for line in in_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    FIG_DIR.mkdir(parents=True, exist_ok=True)

    by_cat = dict(Counter(r["error_category"] for r in records))
    by_split = dict(Counter(r["split"] for r in records))
    by_class = dict(Counter(r["error_class"] or "none" for r in records))
    by_action = dict(Counter(r["recovery_action"] for r in records))

    _bar(by_cat, CATEGORY_ORDER, "Execution error categories", "error category",
         FIG_DIR / "category_distribution.png")
    _bar(by_action, None, "Recovery actions", "recovery action",
         FIG_DIR / "recovery_action_distribution.png", color="#55a868")

    # split x category (stacked)
    split_cat: dict[str, Counter] = defaultdict(Counter)
    for r in records:
        split_cat[r["split"]][r["error_category"]] += 1
    fig, ax = plt.subplots(figsize=(9, 4.8))
    bottoms = [0] * len(SPLIT_ORDER)
    for cat in CATEGORY_ORDER:
        vals = [split_cat[s].get(cat, 0) for s in SPLIT_ORDER]
        ax.bar(SPLIT_ORDER, vals, bottom=bottoms, label=cat)
        bottoms = [b + v for b, v in zip(bottoms, vals)]
    ax.set_title("Records per split, stacked by error category")
    ax.set_ylabel("records")
    ax.legend(fontsize=8, ncol=2)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "split_by_category.png", dpi=150)
    plt.close(fig)

    # top error classes
    top = dict(sorted(by_class.items(), key=lambda kv: kv[1], reverse=True)[:10])
    _bar(top, list(top), "Raw engine error classes (top 10)", "sqlite3 exception class",
         FIG_DIR / "error_class_distribution.png", color="#c44e52")

    # difficulty proxy: rows returned by the failing/executed query, per category
    fig, ax = plt.subplots(figsize=(9, 4.8))
    dist = {c: [r["result_row_count"] for r in records if r["error_category"] == c]
            for c in CATEGORY_ORDER}
    ax.boxplot([dist[c] or [0] for c in CATEGORY_ORDER], tick_labels=CATEGORY_ORDER, showfliers=False)
    ax.set_title("Rows returned by the executed query, per category")
    ax.set_ylabel("result rows")
    ax.tick_params(axis="x", rotation=30)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "difficulty_by_category.png", dpi=150)
    plt.close(fig)

    # execution time (log) for records that ran
    times = [r["execution_time_ms"] for r in records if r["execution_time_ms"] and r["execution_time_ms"] > 0]
    fig, ax = plt.subplots(figsize=(9, 4.8))
    ax.hist(times, bins=40, color="#8172b2")
    ax.set_yscale("log")
    ax.set_title("Execution time of generated queries")
    ax.set_xlabel("milliseconds")
    ax.set_ylabel("records (log)")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "execution_time_distribution.png", dpi=150)
    plt.close(fig)

    stats = {
        "records": len(records),
        "unique_databases": len({r["db_id"] for r in records}),
        "unique_questions": len({r["question"] for r in records}),
        "by_category": by_cat,
        "by_split": by_split,
        "by_split_category": {k: dict(v) for k, v in split_cat.items()},
        "by_error_class": by_class,
        "by_recovery_action": by_action,
    }
    STATS.write_text(json.dumps(stats, indent=2), encoding="utf-8")
    print(json.dumps(stats, indent=2))
    print(f"\nFigures written to {FIG_DIR}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="in_path", default=str(DEFAULT_IN))
    args = ap.parse_args()
    main(Path(args.in_path))
