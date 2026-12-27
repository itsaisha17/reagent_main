"""Contract between the agent (Phase 3) and Teammate 2's ML classifier."""
from dataclasses import dataclass
from enum import Enum
from typing import Protocol


class FailureType(str, Enum):
    NONE = "none"
    SYNTAX_ERROR = "syntax_error"
    SCHEMA_ERROR = "schema_error"  # wrong table or column name
    TIMEOUT = "timeout"
    INCOMPLETE_RESULT = "incomplete_result"
    WRONG_AGGREGATION = "wrong_aggregation"
    OTHER = "other"


class RecoveryAction(str, Enum):
    NONE = "none"
    FIX_SYNTAX = "fix_syntax"
    RELINK_SCHEMA = "relink_schema"
    SIMPLIFY_QUERY = "simplify_query"
    REVIEW_FILTERS = "review_filters"
    REVIEW_AGGREGATION = "review_aggregation"
    REGENERATE = "regenerate"


@dataclass
class Diagnosis:
    failure_type: FailureType
    action: RecoveryAction
    confidence: float = 1.0


class FailureClassifier(Protocol):
    """Rule-based and ML recovery will both implement this one method."""

    def diagnose(self, log: dict) -> Diagnosis: ...


# The classifier sees EXACTLY these fields (plus the question) and nothing else. They are also
# what the log stores, so training data and run-time input have the same shape.
# Reference answers and injected-failure labels are never part of it.
CLASSIFIER_FIELDS = ("attempt", "sql", "execution_status", "error", "execution_time_ms",
                     "row_count", "truncated", "validation_status", "validation_reason",
                     "validation_flags", "retry_count")


class FailureInjector(Protocol):
    """Teammate 3's failure injection plugs in here. Applied to the FIRST generated SQL only."""

    name: str

    def __call__(self, question: str, sql: str) -> str: ...
