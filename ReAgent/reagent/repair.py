"""Builds the repair prompt. The same builder is used by rule and ML modes, so both get
identical help once a recovery action has been chosen."""
import difflib
import re

from .config import Config
from .interfaces import RecoveryAction

INSTRUCTIONS = {
    RecoveryAction.FIX_SYNTAX: "Fix the SQLite syntax error. Keep the meaning of the query unchanged. "
                               "Use only SQLite functions.",
    RecoveryAction.RELINK_SCHEMA: "A table or column name is wrong. Use only names that exist in the "
                                  "schema and qualify columns with table aliases.",
    RecoveryAction.SIMPLIFY_QUERY: "The query was too slow. Rewrite it more cheaply: join tables with explicit "
                                   "ON conditions, avoid recursive queries and cross joins, aggregate in SQL.",
    RecoveryAction.REVIEW_FILTERS: "The result looks incomplete. Re-check WHERE conditions and exact text "
                                   "values (for example order status), join types, and whether the "
                                   "question needs an aggregate instead of a long list.",
    RecoveryAction.REVIEW_AGGREGATION: "Re-check the aggregation: the right function (SUM, AVG, COUNT), "
                                       "GROUP BY for any breakdown, and the revenue definition.",
    RecoveryAction.REGENERATE: "The previous attempt failed. Write a new query from scratch.",
}


def schema_hint(error: str, names: dict) -> str:
    match = re.search(r"no such (table|column): (\S+)", error or "")
    if match:
        kind, bad = match.group(1), match.group(2).split(".")[-1]
        pool = list(names) if kind == "table" else sorted({c for cols in names.values() for c in cols})
        close = difflib.get_close_matches(bad, pool, n=3, cutoff=0.5)
        hint = f"Hint: '{bad}' does not exist."
        return hint + (f" Closest existing {kind} names: {', '.join(close)}." if close else "")
    if "ambiguous column" in (error or ""):
        return "Hint: put a table alias in front of the ambiguous column."
    return ""


def problem_text(state: dict, config: Config) -> str:
    if state["execution_status"] == "timeout":
        return f"The query was stopped after {config.timeout_s} seconds."
    if state["execution_status"] == "error":
        return state["error"]
    return state["validation_reason"]


def build_repair_prompt(action: RecoveryAction, state: dict, config: Config, names: dict) -> str:
    hint = schema_hint(state.get("error"), names) if state["execution_status"] == "error" else ""
    return (f"Schema:\n{state['schema']}\n\nQuestion: {state['question']}\n\n"
            f"Previous SQL:\n{state['sql']}\n\nProblem detected: {problem_text(state, config)}\n"
            f"{hint + chr(10) if hint else ''}\nInstruction: {INSTRUCTIONS[action]}\n\nCorrected SQL:")
