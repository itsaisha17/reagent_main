"""Validate the custom SQL *execution-failure* dataset (dataset/out/execution_dataset.jsonl).

Every record is re-checked against the engine so the dataset stays traceable to real runs:

  1. structure  - all required fields present and non-empty;
  2. uniqueness - no duplicate example_id, no duplicate full rows;
  3. replay     - re-execute `generated_sql` and require the recorded execution_status and
                  error message to reproduce; re-execute `corrected_sql` and require success;
  4. labels     - `error_category` must agree with the observed engine behaviour;
  5. splits     - a database must not appear in more than one of train/validation/test.

Writes dataset/out/validation_report.json and prints a summary.

Usage (from the ReAgent directory):
    python dataset/validate_dataset.py
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from reagent.database import execute_query  # noqa: E402

SPIDER_DIR = ROOT / "dataset" / "_raw" / "spider" / "spider_data"
DEFAULT_IN = ROOT / "dataset" / "out" / "execution_dataset.jsonl"
DEFAULT_REPORT = ROOT / "dataset" / "out" / "validation_report.json"

EXEC_TIMEOUT = 5.0
TIMEOUT_EXEC_TIMEOUT = 0.4
MAX_ROWS = 200

REQUIRED = [
    "example_id", "source", "db_id", "question", "database_schema", "generated_sql",
    "reference_sql", "execution_status", "error_category", "recovery_action",
    "corrected_sql", "final_status", "split",
]

def _is_timeout_abort(r: dict) -> bool:
    """True if the engine shows a timeout *abort* for this run.

    The engine stops a runaway query with a progress handler; SQLite surfaces
    that as ``OperationalError: interrupted``. Whether the engine then reports
    ``timeout`` or ``error`` depends on a wall-clock race, so for the timeout
    category (infinite recursions by construction) both labels are accepted.
    """
    if r["status"] == "timeout":
        return True
    return r["status"] == "error" and "interrupt" in r["error"].lower()


# what the engine must show for each label (None = any)
CATEGORY_RULES = {
    "none": lambda r: r["status"] == "success",
    "syntax_error": lambda r: r["status"] == "error" and "syntax error" in r["error"].lower(),
    "schema_error": lambda r: r["status"] == "error" and (
        "no such table" in r["error"].lower() or "no such column" in r["error"].lower()),
    "type_error": lambda r: r["status"] == "error" and "datatype mismatch" in r["error"].lower(),
    "timeout": _is_timeout_abort,
    "logical_error": lambda r: r["status"] == "success",
    "incomplete_result": lambda r: r["status"] == "success",
}


def db_path(db_id: str, spider_dir: Path) -> str:
    return str(spider_dir / "database" / db_id / f"{db_id}.sqlite")


def _replay(db: str, sql: str, is_timeout: bool) -> dict:
    res = execute_query(db, sql,
                        timeout_s=TIMEOUT_EXEC_TIMEOUT if is_timeout else EXEC_TIMEOUT,
                        max_rows=MAX_ROWS)
    return {"status": res.status, "error": res.error or ""}


def validate(in_path: Path, report_path: Path, spider_dir: Path) -> dict:
    records = [json.loads(line) for line in in_path.read_text(encoding="utf-8").splitlines() if line.strip()]

    problems: list[dict] = []
    seen_ids: Counter = Counter()
    seen_rows: Counter = Counter()

    n_missing = 0
    replay_fail = 0
    label_fail = 0
    final_fail = 0
    replay_checked = 0

    for i, r in enumerate(records):
        rid = r.get("example_id", f"<row {i}>")

        # 1. structure
        missing = [f for f in REQUIRED if r.get(f) in (None, "")]
        if missing:
            n_missing += 1
            problems.append({"example_id": rid, "kind": "missing_fields", "fields": missing})

        # 2. uniqueness
        seen_ids[r.get("example_id")] += 1
        seen_rows[tuple(sorted(r.items(), key=lambda kv: kv[0]))] += 1

        # 3. replay the generated query
        db = db_path(r["db_id"], spider_dir)
        if not Path(db).exists():
            replay_fail += 1
            problems.append({"example_id": rid, "kind": "missing_db", "db_id": r["db_id"]})
            continue
        got = _replay(db, r["generated_sql"], is_timeout=(r["error_category"] == "timeout"))
        replay_checked += 1
        ok_replay = (_is_timeout_abort(got) if r["error_category"] == "timeout"
                     else got["status"] == r["execution_status"])
        if not ok_replay:
            replay_fail += 1
            problems.append({"example_id": rid, "kind": "replay_status_mismatch",
                             "recorded": r["execution_status"], "observed": got["status"]})

        # 4. label consistency with observed behaviour
        rule = CATEGORY_RULES.get(r["error_category"])
        if rule is None or not rule(got):
            label_fail += 1
            problems.append({"example_id": rid, "kind": "label_mismatch",
                             "category": r["error_category"], "observed_error": got["error"]})

        # replay the corrected (gold) query - must succeed
        corr = execute_query(db, r["corrected_sql"], timeout_s=EXEC_TIMEOUT, max_rows=MAX_ROWS)
        if corr.status != "success" or r["final_status"] != "success":
            final_fail += 1
            problems.append({"example_id": rid, "kind": "final_not_success",
                             "corrected_status": corr.status})

    dup_ids = sum(c - 1 for c in seen_ids.values() if c > 1)
    dup_rows = sum(c - 1 for c in seen_rows.values() if c > 1)

    # 5. split leakage - a db_id must live in exactly one split
    db_splits: dict[str, set] = defaultdict(set)
    for r in records:
        db_splits[r["db_id"]].add(r["split"])
    leaked = {db: sorted(s) for db, s in db_splits.items() if len(s) > 1}

    by_category = dict(Counter(r["error_category"] for r in records))
    by_split = dict(Counter(r["split"] for r in records))
    by_split_cat: dict[str, dict] = {}
    for r in records:
        by_split_cat.setdefault(r["split"], Counter())[r["error_category"]] += 1
    by_split_cat = {k: dict(v) for k, v in by_split_cat.items()}

    counts = list(by_category.values())
    balance_ratio = round(min(counts) / max(counts), 3) if counts else 0.0

    report = {
        "records": len(records),
        "checks": {
            "missing_field_rows": n_missing,
            "duplicate_example_ids": dup_ids,
            "duplicate_rows": dup_rows,
            "replay_checked": replay_checked,
            "replay_failures": replay_fail,
            "label_mismatches": label_fail,
            "final_not_success": final_fail,
            "split_leaks": len(leaked),
        },
        "by_category": by_category,
        "by_split": by_split,
        "by_split_category": by_split_cat,
        "category_balance_ratio": balance_ratio,
        "unique_databases": len(db_splits),
        "split_leaked_dbs": leaked,
        "problems": problems[:100],
    }
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    ok = (n_missing == dup_ids == dup_rows == replay_fail == label_fail
          == final_fail == len(leaked) == 0)
    print(json.dumps(report, indent=2))
    print("\nRESULT:", "PASS - all records traceable and consistent" if ok else "FAIL - see problems")
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="in_path", default=str(DEFAULT_IN))
    ap.add_argument("--report", default=str(DEFAULT_REPORT))
    ap.add_argument("--spider-dir", default=str(SPIDER_DIR))
    args = ap.parse_args()
    validate(Path(args.in_path), Path(args.report), Path(args.spider_dir))
