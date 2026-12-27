import csv
import json

import pytest

from reagent.agent import ReAgent
from reagent.config import Config
from reagent.runlog import RunLogger, jsonl_to_attempt_csv
from scripts.create_sample_db import create_db
from tests.helpers import ScriptedLLM


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    return create_db(str(tmp_path_factory.mktemp("data") / "t.db"))


def make(db, tmp_path, llm, **kw):
    cfg = Config(db_path=db, log_path=str(tmp_path / "runs.jsonl"), **kw)
    return ReAgent(cfg, llm=llm, logger=RunLogger(cfg.log_path)), cfg


def test_required_fields_are_logged(db, tmp_path):
    agent, cfg = make(db, tmp_path, ScriptedLLM("SELECT COUNT(*) FROM orders"))
    rec = agent.ask("How many orders are there?")
    for key in ("question", "final_sql", "error", "execution_status", "execution_time_ms",
                "retry_count", "validation_status", "mode", "model", "llm_calls", "attempts"):
        assert key in rec
    lines = open(cfg.log_path).read().splitlines()
    assert len(lines) == 1 and json.loads(lines[0])["run_id"] == rec["run_id"]
    assert rec["llm_calls"] == 2  # one SQL call + one answer call
    assert rec["reference_match"] is None  # no reference given


def test_reference_match_is_separate_from_success(db, tmp_path):
    agent, _ = make(db, tmp_path, ScriptedLLM("SELECT COUNT(*) FROM order_items"))
    rec = agent.ask("How many orders are there?", reference_sql="SELECT COUNT(*) FROM orders")
    assert rec["execution_status"] == "success"
    assert rec["validation_status"] == "passed_basic"
    assert rec["reference_match"] is False


def test_csv_export_has_one_row_per_attempt(db, tmp_path):
    agent, cfg = make(db, tmp_path, ScriptedLLM("SELEC 1", "SELECT COUNT(*) FROM orders"), mode="rule")
    agent.ask("How many orders are there?")
    df = jsonl_to_attempt_csv(cfg.log_path, str(tmp_path / "a.csv"))
    assert len(df) == 2
    rows = list(csv.DictReader(open(tmp_path / "a.csv")))
    assert rows[0]["failure_type"] == "syntax_error" and rows[0]["question"]


def test_infrastructure_failure_is_logged_not_lost(db, tmp_path):
    class Down:
        def generate(self, system, user):
            raise ConnectionError("ollama not running")
    agent, cfg = make(db, tmp_path, Down())
    rec = agent.ask("anything")
    assert rec["execution_status"] == "agent_error" and "ollama" in rec["error"]
    assert len(open(cfg.log_path).read().splitlines()) == 1


def test_invalid_config_is_rejected():
    with pytest.raises(ValueError):
        Config(mode="magic")
    with pytest.raises(ValueError):
        Config(max_retries=-1)
