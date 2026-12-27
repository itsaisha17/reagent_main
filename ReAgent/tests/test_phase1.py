"""Tests use a fake LLM, so they run without Ollama and give the same result every time."""
import pytest

from reagent.config import Config
from reagent.database import execute_query
from reagent.graph import build_graph, extract_sql
from reagent.validation import matches_reference
from scripts.create_sample_db import create_db


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    return create_db(str(tmp_path_factory.mktemp("data") / "test.db"))


class FakeLLM:
    def __init__(self, sql):
        self.replies = [sql, "Here is the answer."]

    def generate(self, system, user):
        return self.replies.pop(0)


def run(db, sql):
    return build_graph(FakeLLM(sql), Config(db_path=db)).invoke({"question": "q"})


def test_successful_query(db):
    state = run(db, "```sql\nSELECT COUNT(*) FROM orders;\n```")
    assert state["execution_status"] == "success"
    assert state["rows"] == [(300,)]
    assert state["validation_status"] == "passed_basic"


@pytest.mark.parametrize("sql,message", [
    ("SELEC * FROM orders", "syntax error"),
    ("SELECT * FROM sales", "no such table"),
    ("SELECT total FROM orders", "no such column"),
])
def test_sql_errors_are_captured(db, sql, message):
    state = run(db, sql)
    assert state["execution_status"] == "error"
    assert message in state["error"]
    assert state["validation_status"] == "not_run"


@pytest.mark.parametrize("sql", ["DELETE FROM orders", "DROP TABLE orders",
                                 "SELECT 1; DELETE FROM orders"])
def test_writes_are_blocked(db, sql):
    assert execute_query(db, sql).status == "error"
    assert execute_query(db, "SELECT COUNT(*) FROM orders").rows == [(300,)]


def test_timeout(db):
    slow = ("WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM c) "
            "SELECT COUNT(*) FROM c")
    assert execute_query(db, slow, timeout_s=0.2).status == "timeout"


def test_empty_and_truncated_results_are_suspect(db):
    assert run(db, "SELECT * FROM orders WHERE order_id < 0")["validation_status"] == "suspect"
    assert run(db, "SELECT * FROM orders")["validation_status"] == "suspect"


def test_success_is_not_correctness(db):
    wrong = execute_query(db, "SELECT COUNT(*) FROM order_items")
    right = execute_query(db, "SELECT COUNT(*) FROM orders")
    assert wrong.status == "success"
    assert not matches_reference(wrong.rows, right.rows)


def test_extract_sql_removes_thinking():
    assert extract_sql("<think>hmm</think>\nSELECT 1") == "SELECT 1"
