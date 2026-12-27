"""Structured logging: one JSON line per question (JSONL) and a flat CSV export per attempt."""
import json
from pathlib import Path

import pandas as pd


class RunLogger:
    def __init__(self, path: str):
        self.path = Path(path)

    def write(self, record: dict):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")


def read_runs(path: str) -> list:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


RUN_COLUMNS = ("run_id", "mode", "classifier", "injector", "question", "reference_match")


def jsonl_to_attempt_csv(jsonl_path: str, csv_path: str) -> pd.DataFrame:
    """One row per execution attempt: the table Teammate 2 trains on."""
    rows = []
    for run in read_runs(jsonl_path):
        for attempt in run["attempts"]:
            row = {k: run.get(k) for k in RUN_COLUMNS}
            row.update(attempt)
            row["validation_flags"] = "|".join(attempt.get("validation_flags") or [])
            rows.append(row)
    df = pd.DataFrame(rows)
    Path(csv_path).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv_path, index=False)
    return df
