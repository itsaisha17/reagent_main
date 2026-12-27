"""Thin HTTP layer for the frontend. Run:  uvicorn reagent.api:app --reload --port 8000

It exposes ReAgent.ask() and the saved logs. Reference answers are NOT accepted here:
they belong to offline evaluation, not to a user-facing app.
"""
import os
from dataclasses import replace
from functools import lru_cache

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .agent import ReAgent
from .config import MODES, Config
from .injection import INJECTORS
from .runlog import read_runs

app = FastAPI(title="ReAgent API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("REAGENT_CORS", "http://localhost:5173,http://localhost:3000").split(","),
    allow_methods=["*"], allow_headers=["*"])


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    mode: str | None = None      # baseline | rule | ml (default: server setting)
    inject: str | None = None    # syntax | schema | timeout | incomplete | aggregation (demo only)


@lru_cache(maxsize=16)
def make_agent(mode: str, inject: str | None) -> ReAgent:
    config = replace(Config(), mode=mode)
    return ReAgent(config, injector=INJECTORS.get(inject))


def _summary(run: dict) -> dict:
    keys = ("run_id", "timestamp_utc", "mode", "question", "execution_status", "validation_status",
            "retry_count", "recovered", "retries_exhausted", "injector", "total_time_ms")
    return {k: run.get(k) for k in keys}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/config")
def get_config():
    c = Config()
    return {"mode": c.mode, "modes": list(MODES), "injectors": sorted(INJECTORS), "model": c.model,
            "provider": c.provider, "max_retries": c.max_retries, "timeout_s": c.timeout_s}


@app.post("/ask")
def ask(req: AskRequest):
    mode = req.mode or Config().mode
    if mode not in MODES:
        raise HTTPException(422, f"mode must be one of {MODES}")
    if req.inject and req.inject not in INJECTORS:
        raise HTTPException(422, f"inject must be one of {sorted(INJECTORS)}")
    record = make_agent(mode, req.inject).ask(req.question)
    if record["execution_status"] == "agent_error":
        raise HTTPException(503, f"Agent could not run: {record['error']}")
    return record


@app.get("/runs")
def list_runs(limit: int = 50):
    path = Config().log_path
    if not os.path.exists(path):
        return []
    return [_summary(r) for r in reversed(read_runs(path)[-max(1, min(limit, 500)):])]


@app.get("/runs/{run_id}")
def get_run(run_id: str):
    path = Config().log_path
    for run in (read_runs(path) if os.path.exists(path) else []):
        if run["run_id"] == run_id:
            return run
    raise HTTPException(404, "Run not found")
