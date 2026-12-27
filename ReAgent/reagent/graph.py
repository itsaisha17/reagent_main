"""LangGraph workflow.

baseline:   generate_sql -> execute_sql -> validate -> compose_answer
rule / ml:  generate_sql -> execute_sql -> validate -> diagnose --(failure found, retries left)--> repair_sql
                                 ^                                                                    |
                                 +--------------------------------------------------------------------+
            diagnose --(no failure, or retries used up)--> compose_answer
"""
import copy
import re
import time

import pandas as pd
from langgraph.graph import END, START, StateGraph

from . import prompts
from .config import Config
from .database import QueryResult, execute_query, get_schema, get_schema_names
from .interfaces import (CLASSIFIER_FIELDS, Diagnosis, FailureClassifier, FailureInjector,
                         FailureType, RecoveryAction)
from .llm import LLMClient
from .repair import build_repair_prompt
from .state import AgentState
from .validation import validate_result


def extract_sql(text: str) -> str:
    """Strip reasoning tags and markdown fences that local models often add."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    fenced = re.search(r"```(?:sql|sqlite)?\s*(.*?)```", text, flags=re.S | re.I)
    return (fenced.group(1) if fenced else text).strip()


def classifier_input(state: AgentState) -> dict:
    """What the classifier is allowed to see: the question plus the latest attempt's log fields."""
    attempt = state["attempts"][-1]
    return {"question": state["question"], **{k: attempt[k] for k in CLASSIFIER_FIELDS}}


def build_graph(llm: LLMClient, config: Config, classifier: FailureClassifier | None = None,
                injector: FailureInjector | None = None):
    recovery = config.mode != "baseline"
    if recovery and classifier is None:
        raise ValueError(f"Mode '{config.mode}' needs a classifier")

    def generate_sql(state: AgentState):
        schema = get_schema(config.db_path)
        reply = llm.generate(prompts.SQL_SYSTEM,
                             prompts.SQL_USER.format(schema=schema, question=state["question"]))
        llm_sql = extract_sql(reply)
        sql = injector(state["question"], llm_sql) if injector else llm_sql
        return {"schema": schema, "sql": sql, "llm_sql": llm_sql, "retry_count": 0, "attempts": []}

    def execute_sql(state: AgentState):
        r = execute_query(config.db_path, state["sql"], config.timeout_s, config.max_rows)
        return {"execution_status": r.status, "error": r.error, "columns": r.columns,
                "rows": r.rows, "truncated": r.truncated, "execution_time_ms": r.execution_time_ms}

    def validate(state: AgentState):
        result = QueryResult(state["execution_status"], rows=state["rows"], truncated=state["truncated"])
        report = validate_result(state["question"], state["sql"], result)
        previous = state["attempts"][-1]["sql"] if state["attempts"] else None
        attempt = {
            "attempt": len(state["attempts"]), "retry_count": state["retry_count"],
            "sql": state["sql"], "sql_changed": None if previous is None else state["sql"] != previous,
            "execution_status": state["execution_status"], "error": state["error"],
            "execution_time_ms": state["execution_time_ms"], "row_count": len(state["rows"]),
            "truncated": state["truncated"], "validation_status": report.status,
            "validation_reason": report.reason, "validation_flags": report.flags,
            # filled in by the diagnose node (rule / ml modes only):
            "failure_type": None, "recovery_action": None, "classifier_confidence": None,
            "diagnosis_time_ms": None, "classifier_error": None,
        }
        return {"validation_status": report.status, "validation_reason": report.reason,
                "validation_flags": report.flags, "attempts": state["attempts"] + [attempt]}

    def diagnose(state: AgentState):
        log = classifier_input(state)
        failed = log["execution_status"] != "success" or log["validation_status"] == "suspect"
        start, error = time.perf_counter(), None
        try:
            d = classifier.diagnose(copy.deepcopy(log))
            d = Diagnosis(FailureType(d.failure_type), RecoveryAction(d.action), float(d.confidence))
        except Exception as exc:  # a buggy classifier must not crash the run; we record it
            error = f"{type(exc).__name__}: {exc}"
            d = (Diagnosis(FailureType.OTHER, RecoveryAction.REGENERATE, 0.0) if failed
                 else Diagnosis(FailureType.NONE, RecoveryAction.NONE, 0.0))
        attempts = [dict(a) for a in state["attempts"]]
        attempts[-1].update(failure_type=d.failure_type.value, recovery_action=d.action.value,
                            classifier_confidence=d.confidence, classifier_error=error,
                            diagnosis_time_ms=round((time.perf_counter() - start) * 1000, 3))
        return {"attempts": attempts, "failure_type": d.failure_type.value,
                "recovery_action": d.action.value}

    def route_after_diagnosis(state: AgentState):
        if state["failure_type"] == "none" or state["recovery_action"] == "none":
            return "compose_answer"
        if state["retry_count"] >= config.max_retries:  # the loop guard
            return "compose_answer"
        return "repair_sql"

    def repair_sql(state: AgentState):
        action = RecoveryAction(state["recovery_action"])
        prompt = build_repair_prompt(action, state, config, get_schema_names(config.db_path))
        reply = llm.generate(prompts.SQL_SYSTEM, prompt)
        return {"sql": extract_sql(reply), "retry_count": state["retry_count"] + 1}

    def compose_answer(state: AgentState):
        exhausted = recovery and state["failure_type"] != "none" and state["recovery_action"] != "none"
        if state["execution_status"] != "success":
            return {"retries_exhausted": exhausted,
                    "answer": f"I could not answer this. The query failed: {state['error']}"}
        if not state["rows"]:
            return {"retries_exhausted": exhausted,
                    "answer": "The query ran but returned no data, so I cannot confirm an answer."}
        table = pd.DataFrame(state["rows"], columns=state["columns"]).head(20).to_string(index=False)
        text = llm.generate(prompts.ANSWER_SYSTEM,
                            prompts.ANSWER_USER.format(question=state["question"], table=table))
        text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
        if state["validation_status"] == "suspect":
            text += f"\nWarning: {state['validation_reason']}."
        return {"retries_exhausted": exhausted, "answer": text}

    g = StateGraph(AgentState)
    g.add_node("generate_sql", generate_sql)
    g.add_node("execute_sql", execute_sql)
    g.add_node("validate", validate)
    g.add_node("compose_answer", compose_answer)
    g.add_edge(START, "generate_sql")
    g.add_edge("generate_sql", "execute_sql")
    g.add_edge("execute_sql", "validate")
    if recovery:
        g.add_node("diagnose", diagnose)
        g.add_node("repair_sql", repair_sql)
        g.add_edge("validate", "diagnose")
        g.add_conditional_edges("diagnose", route_after_diagnosis,
                                {"repair_sql": "repair_sql", "compose_answer": "compose_answer"})
        g.add_edge("repair_sql", "execute_sql")
    else:
        g.add_edge("validate", "compose_answer")
    g.add_edge("compose_answer", END)
    return g.compile()
