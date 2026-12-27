"""Run-time checks. Passing them does NOT prove the answer is correct.

They use only information the agent really has: the question, the SQL and the result.
Reference answers are used separately, for evaluation only (matches_reference).
"""
import re
from dataclasses import dataclass, field

from .database import QueryResult

REASONS = {
    "empty_result": "Query returned no rows",
    "all_null": "All returned values are NULL",
    "truncated": "Result was cut off at the row limit",
    "missing_aggregate": "Question asks for a total/count/average but SQL has no aggregate",
    "aggregate_function_mismatch": "Aggregate function does not match the question (SUM/AVG/COUNT)",
    "missing_group_by": "Question asks for a breakdown but SQL has no GROUP BY",
    "group_by_without_aggregate": "SQL has GROUP BY but no aggregate function",
    "revenue_definition": "Revenue query does not use quantity*unit_price on completed orders",
}
INCOMPLETE_FLAGS = ("empty_result", "all_null", "truncated")
AGGREGATION_FLAGS = ("missing_aggregate", "aggregate_function_mismatch", "missing_group_by",
                     "group_by_without_aggregate", "revenue_definition")


@dataclass
class ValidationReport:
    status: str                      # not_run | suspect | passed_basic
    reason: str
    flags: list = field(default_factory=list)


def _bare(sql: str) -> str:
    """Lower-case SQL with string literals removed."""
    return re.sub(r"'(?:[^']|'')*'", "''", sql.lower())


def sql_heuristics(question: str, sql: str) -> list:
    """Approximate aggregation checks (keyword based, so false alarms are possible).

    The revenue rule is specific to the sample sales schema: adapt it to your own database.
    """
    q, raw, s = question.lower(), sql.lower(), _bare(sql)
    fn = lambda name: bool(re.search(rf"\b{name}\s*\(", s))
    has_agg = any(fn(n) for n in ("count", "sum", "avg", "min", "max"))
    has_group = bool(re.search(r"\bgroup\s+by\b", s))
    wants_avg = bool(re.search(r"\b(average|avg|mean)\b", q))
    wants_count = bool(re.search(r"\b(how many|number of|count)\b", q))
    wants_sum = bool(re.search(r"\b(total|sum)\b", q))
    flags = []
    if (wants_avg or wants_count or wants_sum) and not has_agg:
        flags.append("missing_aggregate")
    elif has_agg:
        if wants_avg and not fn("avg"):
            flags.append("aggregate_function_mismatch")
        elif not wants_avg and wants_sum and not (fn("sum") or fn("count")):
            flags.append("aggregate_function_mismatch")
        elif not wants_avg and wants_count and not (fn("count") or fn("sum")):
            flags.append("aggregate_function_mismatch")
    if has_agg and not has_group and re.search(r"\b(per|each)\s+\w+|\bby\s+(?!the\b|a\b|an\b)\w+", q):
        flags.append("missing_group_by")
    if has_group and not has_agg:
        flags.append("group_by_without_aggregate")
    if has_agg and re.search(r"\brevenue\b", q):
        if not ("quantity" in raw and "unit_price" in raw and "completed" in raw):
            flags.append("revenue_definition")
    return flags


def validate_result(question: str, sql: str, result: QueryResult) -> ValidationReport:
    if result.status != "success":
        return ValidationReport("not_run", "Query did not execute")
    flags = []
    if not result.rows:
        flags.append("empty_result")
    elif all(v is None for row in result.rows for v in row):
        flags.append("all_null")
    if result.truncated:
        flags.append("truncated")
    flags += sql_heuristics(question, sql)
    if flags:
        return ValidationReport("suspect", "; ".join(REASONS[f] for f in flags), flags)
    return ValidationReport("passed_basic", "No obvious problem (correctness not verified)")


def _normalise(rows, ordered: bool):
    cleaned = [tuple(round(v, 2) if isinstance(v, float) else v for v in row) for row in rows]
    return cleaned if ordered else sorted(cleaned, key=repr)


def matches_reference(rows, reference_rows, ordered: bool = False) -> bool:
    """For evaluation only: compare values with a trusted answer (column names ignored).

    Never give this to the agent or the ML classifier, or the experiment leaks answers.
    """
    return _normalise(rows, ordered) == _normalise(reference_rows, ordered)
