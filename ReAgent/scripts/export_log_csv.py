"""python scripts/export_log_csv.py [logs/runs.jsonl] [logs/attempts.csv]"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reagent.runlog import jsonl_to_attempt_csv

if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else "logs/runs.jsonl"
    dst = sys.argv[2] if len(sys.argv) > 2 else "logs/attempts.csv"
    print(f"Wrote {len(jsonl_to_attempt_csv(src, dst))} attempt rows to {dst}")
