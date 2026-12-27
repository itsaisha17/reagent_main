import pytest

from reagent.agent import ReAgent
from reagent.classifiers import load_classifier
from reagent.config import Config
from reagent.injection import INJECTORS
from reagent.runlog import RunLogger
from scripts.create_sample_db import create_db
from tests.helpers import AlwaysRegenerate, BrokenClassifier, ScriptedLLM

COUNT_ORDERS = "SELECT COUNT(*) FROM orders"
REVENUE = ("SELECT SUM(i.quantity*i.unit_price) FROM order_items i "
           "JOIN orders o USING(order_id) WHERE o.status='completed'")


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    return create_db(str(tmp_path_factory.mktemp("data") / "t.db"))


def make(db, tmp_path, llm, mode="rule", classifier=None, injector=None, **kw):
    cfg = Config(db_path=db, mode=mode, log_path=str(tmp_path / "runs.jsonl"), **kw)
    return ReAgent(cfg, llm=llm, classifier=classifier, injector=injector, logger=RunLogger(cfg.log_path))


# ---- the five failure scenarios, each recovered by rule-based recovery ----------------------
def test_recovers_syntax_error(db, tmp_path):
    agent = make(db, tmp_path, ScriptedLLM("SELEC COUNT(*) FROM orders", COUNT_ORDERS))
    rec = agent.ask("How many orders are there?", reference_sql=COUNT_ORDERS)
    a0 = rec["attempts"][0]
    assert (a0["failure_type"], a0["recovery_action"]) == ("syntax_error", "fix_syntax")
    assert rec["retry_count"] == 1 and rec["recovered"] and rec["reference_match"] is True
    assert rec["attempts"][1]["failure_type"] == "none"


def test_recovers_wrong_table_name_and_hint_contains_close_match(db, tmp_path):
    llm = ScriptedLLM("SELECT COUNT(*) FROM orderz", COUNT_ORDERS)
    rec = make(db, tmp_path, llm).ask("How many orders are there?", reference_sql=COUNT_ORDERS)
    assert rec["attempts"][0]["failure_type"] == "schema_error"
    assert "Closest existing table names: orders" in llm.sql_prompts[1]
    assert rec["reference_match"] is True


def test_recovers_wrong_column_name(db, tmp_path):
    llm = ScriptedLLM("SELECT COUNT(custmer_id) FROM orders", COUNT_ORDERS)
    rec = make(db, tmp_path, llm).ask("How many orders are there?", reference_sql=COUNT_ORDERS)
    assert rec["attempts"][0]["recovery_action"] == "relink_schema"
    assert "customer_id" in llm.sql_prompts[1] and rec["reference_match"] is True


def test_recovers_timeout(db, tmp_path):
    slow = "WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM c) SELECT COUNT(*) FROM c"
    rec = make(db, tmp_path, ScriptedLLM(slow, COUNT_ORDERS), timeout_s=0.3).ask(
        "How many orders are there?", reference_sql=COUNT_ORDERS)
    assert rec["attempts"][0]["execution_status"] == "timeout"
    assert rec["attempts"][0]["failure_type"] == "timeout" and rec["reference_match"] is True


def test_recovers_incomplete_result(db, tmp_path):
    good = "SELECT order_id FROM orders WHERE status='cancelled'"
    rec = make(db, tmp_path, ScriptedLLM("SELECT order_id FROM orders WHERE status='canceled'", good)).ask(
        "List the cancelled orders", reference_sql=good)
    assert rec["attempts"][0]["failure_type"] == "incomplete_result"
    assert rec["attempts"][0]["recovery_action"] == "review_filters"
    assert rec["recovered"] and rec["reference_match"] is True


def test_recovers_wrong_aggregation(db, tmp_path):
    wrong = "SELECT AVG(quantity*unit_price) FROM order_items"
    rec = make(db, tmp_path, ScriptedLLM(wrong, REVENUE)).ask("What is the total revenue?", reference_sql=REVENUE)
    assert rec["attempts"][0]["failure_type"] == "wrong_aggregation"
    assert "aggregate_function_mismatch" in rec["attempts"][0]["validation_flags"]
    assert rec["recovered"] and rec["reference_match"] is True


# ---- modes ------------------------------------------------------------------------------------
def test_baseline_never_recovers(db, tmp_path):
    llm = ScriptedLLM("SELEC COUNT(*) FROM orders", COUNT_ORDERS)
    rec = make(db, tmp_path, llm, mode="baseline").ask("How many orders are there?", reference_sql=COUNT_ORDERS)
    assert rec["retry_count"] == 0 and len(rec["attempts"]) == 1
    assert rec["execution_status"] == "error" and rec["reference_match"] is False
    assert rec["attempts"][0]["failure_type"] is None


def test_ml_mode_uses_placeholder_by_default(db, tmp_path):
    rec = make(db, tmp_path, ScriptedLLM("SELEC 1", COUNT_ORDERS), mode="ml").ask("How many orders are there?")
    assert rec["classifier"] == "placeholder_regenerate"
    assert rec["attempts"][0]["recovery_action"] == "regenerate" and rec["recovered"]


def test_ml_mode_accepts_custom_classifier_and_hides_references(db, tmp_path):
    clf = AlwaysRegenerate()
    rec = make(db, tmp_path, ScriptedLLM("SELEC 1", COUNT_ORDERS), mode="ml", classifier=clf).ask(
        "How many orders are there?", reference_sql=COUNT_ORDERS)
    assert rec["classifier"] == "always_regenerate" and rec["reference_match"] is True
    assert clf.seen and all(not any("reference" in k for k in log) for log in clf.seen)
    assert set(clf.seen[0]) == {"question", "attempt", "sql", "execution_status", "error",
                                "execution_time_ms", "row_count", "truncated", "validation_status",
                                "validation_reason", "validation_flags", "retry_count"}


def test_classifier_can_be_loaded_by_name():
    assert load_classifier("tests.helpers:AlwaysRegenerate").name == "always_regenerate"
    with pytest.raises(ValueError):
        load_classifier("no_colon_here")


def test_broken_classifier_does_not_crash_the_run(db, tmp_path):
    rec = make(db, tmp_path, ScriptedLLM("SELEC 1", COUNT_ORDERS), mode="ml", classifier=BrokenClassifier()).ask(
        "How many orders are there?")
    assert "model file missing" in rec["attempts"][0]["classifier_error"] and rec["recovered"]


# ---- safety and research requirements ---------------------------------------------------------
@pytest.mark.parametrize("retries", [0, 1, 3])
def test_retry_limit_prevents_infinite_loops(db, tmp_path, retries):
    llm = ScriptedLLM("SELEC 1", repeat_last=True)  # never fixes itself
    rec = make(db, tmp_path, llm, max_retries=retries).ask("How many orders are there?")
    assert rec["retry_count"] == retries and len(rec["attempts"]) == retries + 1
    assert rec["retries_exhausted"] is True and not rec["recovered"]
    assert "could not answer" in rec["answer"]


def test_all_recovery_attempts_are_recorded(db, tmp_path):
    llm = ScriptedLLM("SELEC 1", "SELECT COUNT(*) FROM orderz", COUNT_ORDERS)
    rec = make(db, tmp_path, llm).ask("How many orders are there?")
    assert [a["failure_type"] for a in rec["attempts"]] == ["syntax_error", "schema_error", "none"]
    assert [a["sql_changed"] for a in rec["attempts"]] == [None, True, True]


def test_valid_but_wrong_sql_is_not_treated_as_correct(db, tmp_path):
    rec = make(db, tmp_path, ScriptedLLM("SELECT COUNT(*) FROM order_items")).ask(
        "How many orders are there?", reference_sql=COUNT_ORDERS)
    assert rec["validation_status"] == "passed_basic" and rec["retry_count"] == 0
    assert rec["reference_match"] is False  # a silent failure: invisible at run time


def test_recovery_cannot_write_to_database(db, tmp_path):
    rec = make(db, tmp_path, ScriptedLLM("DELETE FROM orders", "DROP TABLE orders", "SELECT COUNT(*) FROM orders")
               ).ask("How many orders are there?", reference_sql=COUNT_ORDERS)
    assert rec["reference_match"] is True  # table still intact, 300 rows


@pytest.mark.parametrize("name,expected", [("syntax", "syntax_error"), ("schema", "schema_error"),
                                           ("timeout", "timeout"), ("incomplete", "incomplete_result"),
                                           ("aggregation", "wrong_aggregation")])
def test_starter_injectors_trigger_the_matching_diagnosis(db, tmp_path, name, expected):
    good = REVENUE if name == "aggregation" else COUNT_ORDERS
    question = "What is the total revenue?" if name == "aggregation" else "How many orders are there?"
    llm = ScriptedLLM(good, good)  # LLM is right both times; the injector breaks the first one
    rec = make(db, tmp_path, llm, injector=INJECTORS[name], timeout_s=0.3).ask(question, reference_sql=good)
    assert rec["attempts"][0]["failure_type"] == expected
    assert rec["injector"] == name and rec["recovered"] and rec["reference_match"] is True
