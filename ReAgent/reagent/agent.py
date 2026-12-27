"""ReAgent: the object the experiments (Teammate 3) call. One `ask()` = one logged run."""
import uuid
from datetime import datetime, timezone


from .classifiers import RuleBasedClassifier, classifier_name, load_classifier
from .config import Config
from .database import execute_query
from .graph import build_graph
from .llm import CountingLLM, LLMClient, build_llm
from .runlog import RunLogger
from .validation import matches_reference


def _failed(attempt: dict) -> bool:
    """Run-time failure signal only. This is NOT answer correctness."""
    return attempt["execution_status"] != "success" or attempt["validation_status"] == "suspect"


class ReAgent:
    def __init__(self, config: Config | None = None, llm: LLMClient | None = None,
                 classifier=None, injector=None, logger: RunLogger | None = None):
        self.config = config or Config()
        self.llm = CountingLLM(llm or build_llm(self.config))
        if self.config.mode == "rule":
            classifier = classifier or RuleBasedClassifier()
        elif self.config.mode == "ml":
            classifier = classifier or load_classifier(self.config.classifier)
        else:
            classifier = None
        self.classifier, self.injector = classifier, injector
        self.logger = logger or RunLogger(self.config.log_path)
        self.graph = build_graph(self.llm, self.config, classifier, injector)

    def ask(self, question: str, reference_sql: str | None = None, reference_rows: list | None = None,
            ordered: bool = False, log: bool = True) -> dict:
        """Run one question and return (and by default log) the full record.

        reference_sql / reference_rows are used AFTER the run to compute `reference_match`.
        The agent and the classifier never see them.
        """
        cfg = self.config
        self.llm.reset()
        started = datetime.now(timezone.utc)
        state, agent_error = {}, None
        try:
            state = self.graph.invoke({"question": question},
                                      config={"recursion_limit": 10 + 6 * cfg.max_retries})
        except Exception as exc:  # e.g. Ollama not running. Logged so the run is not silently lost.
            agent_error = f"{type(exc).__name__}: {exc}"
        total_ms = round((datetime.now(timezone.utc) - started).total_seconds() * 1000, 2)

        attempts = state.get("attempts", [])
        reference_match = None
        if reference_sql is not None:
            result = execute_query(cfg.db_path, reference_sql, timeout_s=60, max_rows=1_000_000)
            if result.status != "success":
                raise ValueError(f"Reference SQL failed: {result.error}")
            reference_rows = result.rows
        if reference_rows is not None:
            reference_match = bool(state.get("execution_status") == "success"
                                   and matches_reference(state["rows"], reference_rows, ordered))

        record = {
            "run_id": uuid.uuid4().hex[:12], "timestamp_utc": started.isoformat(timespec="seconds"),
            "mode": cfg.mode, "provider": cfg.provider, "model": cfg.model,
            "classifier": classifier_name(self.classifier) if self.classifier else None,
            "injector": getattr(self.injector, "name", None) if self.injector else None,
            "max_retries": cfg.max_retries, "timeout_s": cfg.timeout_s, "max_rows": cfg.max_rows,
            "question": question, "final_sql": state.get("sql"),
            "execution_status": state.get("execution_status", "agent_error"),
            "error": agent_error or state.get("error"),
            "execution_time_ms": state.get("execution_time_ms"),
            "validation_status": state.get("validation_status"),
            "validation_reason": state.get("validation_reason"),
            "retry_count": state.get("retry_count"),
            "recovered": bool(attempts and _failed(attempts[0]) and not _failed(attempts[-1])),
            "retries_exhausted": state.get("retries_exhausted"),
            "total_time_ms": total_ms, "llm_calls": self.llm.calls,
            "llm_time_ms": round(self.llm.time_ms, 2),
            "reference_match": reference_match,   # the real correctness signal (evaluation only)
            "answer": state.get("answer"),
            "columns": state.get("columns"),
            "result_preview": [list(r) for r in state.get("rows", [])[:5]],
            "attempts": attempts,
        }
        if log:
            self.logger.write(record)
        return record
