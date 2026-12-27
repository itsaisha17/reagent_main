"""Examples:
    python main.py "What is the total revenue by region?"
    python main.py --mode rule --inject syntax "How many orders are there?"
"""
import argparse
import sys
from dataclasses import replace

import pandas as pd

from reagent.agent import ReAgent
from reagent.config import MODES, Config
from reagent.injection import INJECTORS


def main():
    p = argparse.ArgumentParser()
    p.add_argument("question", nargs="*")
    p.add_argument("--mode", choices=MODES, help="baseline | rule | ml (default: REAGENT_MODE or baseline)")
    p.add_argument("--inject", choices=sorted(INJECTORS), help="damage the first SQL on purpose")
    p.add_argument("--no-log", action="store_true")
    args = p.parse_args()
    question = " ".join(args.question).strip() or input("Question: ").strip()

    config = Config()
    if args.mode:
        config = replace(config, mode=args.mode)
    agent = ReAgent(config, injector=INJECTORS.get(args.inject))
    record = agent.ask(question, log=not args.no_log)
    if record["execution_status"] == "agent_error":
        sys.exit(f"Agent could not run: {record['error']}")

    print(f"\nMode: {record['mode']}   classifier: {record['classifier']}   injector: {record['injector']}")
    for a in record["attempts"]:
        print(f"\nAttempt {a['attempt']}: {a['execution_status']} ({a['execution_time_ms']} ms), "
              f"validation={a['validation_status']} {a['validation_flags']}")
        print("  SQL:", a["sql"])
        if a["error"]:
            print("  Error:", a["error"])
        if a["recovery_action"]:
            print(f"  Diagnosis: {a['failure_type']} -> action: {a['recovery_action']}")
    print(f"\nRetries used: {record['retry_count']}   LLM calls: {record['llm_calls']}   "
          f"recovered: {record['recovered']}   retries exhausted: {record['retries_exhausted']}")
    if record["result_preview"]:
        print(pd.DataFrame(record["result_preview"]).to_string(index=False, header=False))
    print(f"\nAnswer: {record['answer']}")


if __name__ == "__main__":
    main()
