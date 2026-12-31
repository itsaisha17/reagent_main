"""Build a controlled SQL *execution-failure* dataset from Spider (dev split).

Every record is produced by REALLY executing SQL against the Spider SQLite databases
through reagent.database.execute_query (read-only, real engine timeout). No error message
is ever fabricated: a corrupted query is kept only if the engine actually returns the
expected error. `corrected_sql` is the Spider reference query (gold), re-executed to
confirm it succeeds; `final_status` is the REAL result of that execution.

The reference repair (corrected_sql) is NOT produced by the ReAgent model; it is the
ground-truth fix used for evaluation, exactly as in BIRD-CRITIC.

Usage (from the ReAgent directory):
    python dataset/build_dataset.py --limit 0
    python dataset/build_dataset.py --limit 50
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from reagent.database import execute_query, get_schema, get_schema_names  # noqa: E402
from reagent.validation import matches_reference  # noqa: E402

SPIDER_DIR = ROOT / "dataset" / "_raw" / "spider" / "spider_data"
DEFAULT_OUT = ROOT / "dataset" / "out"

TIMEOUT_SQL = ("WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM c) "
               "SELECT COUNT(*) FROM c")
EXEC_TIMEOUT = 5.0
TIMEOUT_EXEC_TIMEOUT = 0.4
MAX_ROWS = 200


# ----------------------------------------------------------------------------- helpers
def load_questions(spider_dir: Path, sources: list[str]) -> list[dict]:
    rows = []
    for src in sources:
        path = spider_dir / f"{src}.json"
        with path.open(encoding="utf-8") as fh:
            for item in json.load(fh):
                rows.append({"spider_split": src, "db_id": item["db_id"],
                             "question": item["question"].strip(), "query": item["query"].strip()})
    return rows


def db_path(spider_dir: Path, db_id: str) -> str:
    return str(spider_dir / "database" / db_id / f"{db_id}.sqlite")


def split_for(db_id: str) -> str:
    h = int(hashlib.md5(db_id.encode()).hexdigest(), 16) % 100
    return "train" if h < 80 else ("validation" if h < 90 else "test")


def example_id(*parts) -> str:
    return hashlib.sha1("||".join(map(str, parts)).encode()).hexdigest()[:16]


def error_class(message: str | None) -> str | None:
    if not message or ":" not in message:
        return None
    return message.split(":", 1)[0].strip()


# ------------------------------------------------------------------- corruption candidates
def cand_syntax(sql: str) -> list[tuple[str, str]]:
    c = []
    if re.search(r"\bSELECT\b", sql, re.I):
        c.append(("SELECT->SELEC", re.sub(r"\bSELECT\b", "SELEC", sql, count=1, flags=re.I)))
    if re.search(r"\bFROM\b", sql, re.I):
        c.append(("FROM->FORM", re.sub(r"\bFROM\b", "FORM", sql, count=1, flags=re.I)))
    if re.search(r"\bWHERE\b", sql, re.I):
        c.append(("WHERE->WHER", re.sub(r"\bWHERE\b", "WHER", sql, count=1, flags=re.I)))
    c.append(("dangling keyword", sql.rstrip().rstrip(";") + " GROUP"))
    if ")" in sql:
        c.append(("drop_closing_paren", sql.replace(")", "", 1)))
    return c


def cand_schema_table(sql: str, names: dict) -> list[tuple[str, str]]:
    out = []
    for t in names:
        if re.search(rf"\b{re.escape(t)}\b", sql, re.I):
            out.append((f"table:{t}->{t}_x",
                        re.sub(rf"\b{re.escape(t)}\b", t + "_x", sql, count=1, flags=re.I)))
    return out


def cand_schema_column(sql: str, names: dict) -> list[tuple[str, str]]:
    out = []
    for _t, cols in names.items():
        for col in cols:
            if col.lower() in ("id",):
                continue
            if re.search(rf"\b{re.escape(col)}\b", sql, re.I):
                out.append((f"column:{col}->{col}_x",
                            re.sub(rf"\b{re.escape(col)}\b", col + "_x", sql, count=1, flags=re.I)))
    return out


def cand_type(sql: str) -> list[tuple[str, str]]:
    out = []
    if re.search(r"\bLIMIT\s+\d+", sql, re.I):
        out.append(("LIMIT n->'x'", re.sub(r"\bLIMIT\s+\d+", "LIMIT 'x'", sql, count=1, flags=re.I)))
    base = sql.rstrip().rstrip(";")
    out.append(("append LIMIT 'x'", base + " LIMIT 'x'"))
    out.append(("append OFFSET 'x'", base + " LIMIT 1 OFFSET 'x'"))
    return out


def cand_logical(sql: str) -> list[tuple[str, str]]:
    out = []
    for a, b in ((">", "<"), ("<", ">"), (">=", "<="), ("<=", ">=")):
        if a in sql:
            out.append((f"operator {a}->{b}", sql.replace(a, b, 1)))
    for a, b in (("MAX", "MIN"), ("MIN", "MAX"), ("COUNT", "SUM"), ("SUM", "COUNT"), ("AVG", "SUM")):
        if re.search(rf"\b{a}\b", sql, re.I):
            out.append((f"aggregate {a}->{b}", re.sub(rf"\b{a}\b", b, sql, count=1, flags=re.I)))
    m = re.search(r"\bWHERE\b.*$", sql, re.I | re.S)
    if m:
        out.append(("drop WHERE clause", sql[:m.start()].rstrip()))
    return out


# ------------------------------------------------------------------------------ builders
def build_normal(db: str, schema: str, q: dict, gold, ref_ok: bool) -> dict:
    return base_record(db, schema, q, sql=q["query"], corruption="none",
                       error_category="none", execution=gold, recovery_action="none",
                       result_matches=ref_ok, final_status="success", final_matches=True)


def base_record(db, schema, q, *, sql, corruption, error_category, execution,
                recovery_action, result_matches, final_status, final_matches) -> dict:
    return {
        "example_id": example_id(q["db_id"], q["question"], corruption),
        "source": "spider",
        "spider_split": q["spider_split"],
        "db_id": q["db_id"],
        "question": q["question"],
        "database_schema": schema,
        "generated_sql": sql,
        "reference_sql": q["query"],
        "corruption": corruption,
        "execution_status": execution.status,
        "error_message": execution.error,
        "error_category": error_category,
        "error_class": error_class(execution.error),
        "execution_time_ms": execution.execution_time_ms,
        "result_row_count": len(execution.rows),
        "result_matches_reference": result_matches,
        "recovery_action": recovery_action,
        "corrected_sql": q["query"],
        "final_status": final_status,
        "final_matches_reference": final_matches,
        "split": split_for(q["db_id"]),
    }


def try_error_scenario(db, schema, q, gold, names, cands, category, action,
                       expect_ok, expect_substr) -> dict | None:
    for label, sql in cands:
        res = execute_query(db, sql, timeout_s=EXEC_TIMEOUT, max_rows=MAX_ROWS)
        if res.status != expect_ok:
            continue
        if expect_substr and expect_substr.lower() not in (res.error or "").lower():
            continue
        return base_record(db, schema, q, sql=sql, corruption=label, error_category=category,
                           execution=res, recovery_action=action, result_matches=None,
                           final_status="success", final_matches=True)
    return None


def build_timeout(db, schema, q) -> dict | None:
    # A runaway recursive CTE cross-joined with the question's own query. It is tied to
    # the question (so generated_sql is unique per question) and ALWAYS really times out;
    # if the engine somehow returns, we drop the example rather than fake it.
    inner = q["query"].rstrip().rstrip(";")
    slow = ("WITH RECURSIVE cnt(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM cnt) "
            f"SELECT COUNT(*) FROM cnt, (SELECT * FROM ({inner}) LIMIT 1)")
    res = execute_query(db, slow, timeout_s=TIMEOUT_EXEC_TIMEOUT, max_rows=MAX_ROWS)
    if res.status != "timeout":
        return None
    return base_record(db, schema, q, sql=slow, corruption="runaway recursive CTE join",
                       error_category="timeout", execution=res,
                       recovery_action="rewrite_efficient_query", result_matches=None,
                       final_status="success", final_matches=True)


def build_logical(db, schema, q, gold) -> dict | None:
    for label, sql in cand_logical(q["query"]):
        res = execute_query(db, sql, timeout_s=EXEC_TIMEOUT, max_rows=MAX_ROWS)
        if res.status != "success" or not res.rows:
            continue
        if matches_reference(res.rows, gold.rows, ordered=False):
            continue  # still the right answer -> not a logical error
        action = "repair_semantics"
        if label.startswith("operator"):
            action = "restore_comparison_operator"
        elif label.startswith("aggregate"):
            action = "fix_aggregate_function"
        elif label.startswith("drop WHERE"):
            action = "restore_filter_clause"
        return base_record(db, schema, q, sql=sql, corruption=label,
                           error_category="logical_error", execution=res,
                           recovery_action=action, result_matches=False,
                           final_status="success", final_matches=True)
    return None


def build_incomplete(db, schema, q, gold) -> dict | None:
    if not gold.rows:
        return None  # nothing to hide
    inner = q["query"].rstrip().rstrip(";")
    sql = f"SELECT * FROM ({inner}) WHERE 1=0"
    res = execute_query(db, sql, timeout_s=EXEC_TIMEOUT, max_rows=MAX_ROWS)
    if res.status != "success" or res.rows:
        return None
    return base_record(db, schema, q, sql=sql, corruption="wrap WHERE 1=0",
                       error_category="incomplete_result", execution=res,
                       recovery_action="remove_result_truncation", result_matches=False,
                       final_status="success", final_matches=True)


# ---------------------------------------------------------------------------------- main
def build(sources: list[str], limit: int, out_dir: Path, spider_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    questions = load_questions(spider_dir, sources)
    print(f"Loaded {len(questions)} questions from {sources}")
    if limit:
        questions = questions[:limit]

    schema_cache: dict[str, str] = {}
    names_cache: dict[str, dict] = {}
    records: list[dict] = []
    seen: set[tuple] = set()
    stats = {"processed": 0, "skipped_gold_failed": 0, "skipped_dup": 0}

    for i, q in enumerate(questions, 1):
        db = db_path(spider_dir, q["db_id"])
        if not Path(db).exists():
            stats["skipped_gold_failed"] += 1
            continue
        if q["db_id"] not in schema_cache:
            schema_cache[q["db_id"]] = get_schema(db)
            names_cache[q["db_id"]] = get_schema_names(db)
        schema = schema_cache[q["db_id"]]
        names = names_cache[q["db_id"]]

        gold = execute_query(db, q["query"], timeout_s=EXEC_TIMEOUT, max_rows=MAX_ROWS)
        if gold.status != "success":
            stats["skipped_gold_failed"] += 1
            continue
        ref_ok = True  # gold IS the reference

        candidates = [
            build_normal(db, schema, q, gold, ref_ok),
            try_error_scenario(db, schema, q, gold, names, cand_syntax(q["query"]),
                               "syntax_error", "fix_syntax", "error", "syntax error"),
            try_error_scenario(db, schema, q, gold, names, cand_schema_table(q["query"], names),
                               "schema_error", "correct_table_name", "error", "no such table")
            or try_error_scenario(db, schema, q, gold, names, cand_schema_column(q["query"], names),
                                  "schema_error", "correct_column_name", "error", "no such column"),
            try_error_scenario(db, schema, q, gold, names, cand_type(q["query"]),
                               "type_error", "fix_type_mismatch", "error", "datatype mismatch"),
            build_timeout(db, schema, q),
            build_logical(db, schema, q, gold),
            build_incomplete(db, schema, q, gold),
        ]

        for rec in candidates:
            if rec is None:
                continue
            key = rec["example_id"]
            if key in seen:
                stats["skipped_dup"] += 1
                continue
            seen.add(key)
            records.append(rec)
        stats["processed"] += 1
        if i % 100 == 0:
            print(f"  {i}/{len(questions)} questions -> {len(records)} records")

    # write JSONL + CSV
    jsonl = out_dir / "execution_dataset.jsonl"
    with jsonl.open("w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    fields = list(records[0].keys())
    with (out_dir / "execution_dataset.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(records)

    by_cat: dict[str, int] = {}
    for rec in records:
        by_cat[rec["error_category"]] = by_cat.get(rec["error_category"], 0) + 1
    summary = {"records": len(records), "questions_in": len(questions),
               "unique_dbs": len({r["db_id"] for r in records}),
               "by_category": by_cat, "build_stats": stats}
    (out_dir / "build_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sources", nargs="+", default=["dev"], choices=["dev", "train", "train_spider"])
    ap.add_argument("--limit", type=int, default=0, help="0 = all questions")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--spider-dir", default=str(SPIDER_DIR))
    args = ap.parse_args()
    srcs = ["train_spider" if s == "train" else s for s in args.sources]
    build(srcs, args.limit, Path(args.out), Path(args.spider_dir))
