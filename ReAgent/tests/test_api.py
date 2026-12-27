import pytest
from fastapi.testclient import TestClient

from reagent import api
from reagent.agent import ReAgent
from reagent.config import Config
from reagent.runlog import RunLogger
from scripts.create_sample_db import create_db
from tests.helpers import ScriptedLLM

GOOD = "SELECT COUNT(*) FROM orders"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db = create_db(str(tmp_path / "t.db"))
    log = str(tmp_path / "runs.jsonl")
    monkeypatch.setenv("REAGENT_LOG", log)

    def fake_make_agent(mode, inject):
        cfg = Config(db_path=db, mode=mode, log_path=log)
        return ReAgent(cfg, llm=ScriptedLLM("SELEC 1", GOOD), injector=api.INJECTORS.get(inject),
                       logger=RunLogger(log))
    monkeypatch.setattr(api, "make_agent", fake_make_agent)
    return TestClient(api.app)


def test_ask_rule_mode_recovers_and_is_listed(client):
    r = client.post("/ask", json={"question": "How many orders are there?", "mode": "rule"})
    body = r.json()
    assert r.status_code == 200 and body["recovered"] and len(body["attempts"]) == 2
    runs = client.get("/runs").json()
    assert runs[0]["run_id"] == body["run_id"] and "attempts" not in runs[0]
    assert client.get(f"/runs/{body['run_id']}").json()["attempts"]


def test_validation_and_errors(client):
    assert client.post("/ask", json={"question": "How many orders?", "mode": "magic"}).status_code == 422
    assert client.post("/ask", json={"question": "How many orders?", "inject": "nope"}).status_code == 422
    assert client.post("/ask", json={"question": "x"}).status_code == 422
    assert client.get("/runs/doesnotexist").status_code == 404
    assert client.get("/config").json()["modes"] == ["baseline", "rule", "ml"]
