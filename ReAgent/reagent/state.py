"""The data passed between LangGraph nodes."""
from typing import TypedDict


class AgentState(TypedDict, total=False):
    question: str
    schema: str
    sql: str                  # the SQL currently being executed
    llm_sql: str              # what the LLM first produced (differs only if a failure was injected)
    columns: list
    rows: list
    truncated: bool
    error: str | None
    execution_status: str
    execution_time_ms: float
    retry_count: int          # number of repairs done so far
    validation_status: str
    validation_reason: str
    validation_flags: list
    attempts: list            # one dict per execution; this becomes the log
    failure_type: str
    recovery_action: str
    retries_exhausted: bool
    answer: str
