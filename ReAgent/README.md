# ReAgent: self-healing text-to-SQL agent (Phases 1-3)

## Structure
    ReAgent/
      main.py                    command line: question, --mode, --inject
      reagent/
        config.py                all settings (model, mode, timeout, max_retries, paths)
        llm.py                   model-independent LLM wrapper + call counter
        database.py              read-only SQLite execution with timeout
        prompts.py / repair.py   generation prompt / repair prompts and hints
        state.py                 data passed between graph nodes
        validation.py            run-time checks + reference comparison (evaluation only)
        interfaces.py            contracts for Teammates 2 and 3
        classifiers.py           rule-based classifier + ML placeholder + loader
        graph.py                 LangGraph workflow with the recovery loop
        agent.py                 ReAgent.ask(): one logged run (what experiments call)
        runlog.py                JSONL logging and CSV export
        injection.py             STARTER failure injectors (Teammate 3 replaces)
      reagent/api.py             FastAPI layer for a frontend (/ask, /runs, /config)
      scripts/create_sample_db.py, scripts/export_log_csv.py
      tests/                     38 tests, no Ollama needed

## The three modes (same code, one setting)
| Mode | What happens after a query |
|------|----------------------------|
| `baseline` | Nothing. Whatever the first query gives is the answer. |
| `rule` | `RuleBasedClassifier` diagnoses the attempt, the LLM repairs, repeat up to `max_retries`. |
| `ml` | Same loop, but the diagnosis comes from the classifier named in `REAGENT_CLASSIFIER`. Without one, `PlaceholderClassifier` is used. |

The placeholder is NOT machine learning (it just says "regenerate" on any visible problem).
Do not report `ml` results until Teammate 2's model is plugged in.
The only difference between `rule` and `ml` is the diagnosis. Repair prompts, retry limit,
timeout and validation are shared, which keeps the comparison fair.

## Graph
    generate_sql -> execute_sql -> validate -> diagnose -> repair_sql -> execute_sql ...  (loop)
                                                       \-> compose_answer  (no failure, or retries used up)

- **validate** records run-time warning flags (`empty_result`, `all_null`, `truncated`,
  `missing_aggregate`, `aggregate_function_mismatch`, `missing_group_by`, `revenue_definition`...).
- **diagnose** gets the log of the latest attempt and returns `Diagnosis(failure_type, action, confidence)`.
- **repair_sql** sends the LLM the schema, question, previous SQL, the problem, close name matches
  (for wrong tables or columns) and an instruction specific to the chosen action.
- **Loop guard**: `retry_count >= max_retries` ends the loop (default 2, so at most 3 executions per question).
  LangGraph's own `recursion_limit` is a second guard.
- A classifier that crashes is recorded in `classifier_error` and does not stop the run.

| Failure | How the rules detect it | Action |
|---|---|---|
| Syntax error | SQLite error text | `fix_syntax` |
| Wrong table/column | "no such table/column" (+ close-match hint) | `relink_schema` |
| Timeout | Query exceeded `timeout_s` | `simplify_query` |
| Incomplete result | empty, all NULL, or cut off at `max_rows` | `review_filters` |
| Wrong aggregation | keyword checks of question vs SQL | `review_aggregation` |

## Logging
`python main.py ...` appends one JSON line per question to `logs/runs.jsonl`
(`--no-log` disables it). Required fields: `question`, `final_sql`, `error`, `execution_status`,
`execution_time_ms`, `retry_count`, `validation_status`. Also: `mode`, `model`, `classifier`,
`injector`, `recovered`, `retries_exhausted`, `llm_calls`, `llm_time_ms`, `total_time_ms`,
`reference_match`, and `attempts` (one entry per execution, with its SQL, error, flags,
diagnosis and `diagnosis_time_ms`). Every repair is therefore recorded.

    python scripts/export_log_csv.py logs/runs.jsonl logs/attempts.csv   # one row per attempt

## Install and run
    pip install -r requirements.txt          # Python 3.11+
    ollama pull qwen2.5-coder:7b
    python scripts/create_sample_db.py
    python main.py "What is the total revenue by region?"
    python main.py --mode rule --inject syntax "How many orders were cancelled?"
    python main.py --mode ml   --inject aggregation "What is the total revenue?"

`--inject` damages the first query on purpose (`syntax`, `schema`, `timeout`, `incomplete`,
`aggregation`), so you can watch recovery with a real model. Baseline vs rule on the same
injection is your first mini-experiment, not a result: you need many questions to say anything.

## API for the frontend (optional)
    uvicorn reagent.api:app --reload --port 8000     # docs at http://localhost:8000/docs
`POST /ask {question, mode, inject}` returns the full run record; `GET /runs` and `GET /runs/{id}` read the log;
`GET /config` lists modes and injectors. Allowed browser origins: `REAGENT_CORS` (default localhost:5173 and :3000).

## Test
    python -m pytest -v                       # all
    python -m pytest -v tests/test_phase1.py  # SQL execution, read-only, timeout
    python -m pytest -v tests/test_phase2_logging.py
    python -m pytest -v tests/test_phase3_recovery.py -k "recovers"   # the five scenarios

Tests use a scripted fake LLM, so they check the workflow, not the quality of a real model.

## Important: success is not correctness
Two different signals are logged:
- `recovered`: a run-time heuristic (the first attempt looked failed, the last looks fine).
- `reference_match`: the real result. Pass `reference_sql` (or `reference_rows`) to `agent.ask()`.

The agent and classifier never see the reference (`test_ml_mode_accepts_custom_classifier_and_hides_references`).
A valid query returning wrong numbers is a *silent failure*; with the checks above it is invisible
(`test_valid_but_wrong_sql_is_not_treated_as_correct`). Report `reference_match`, not `recovered`.

## Contracts for teammates
**Teammate 2 (classifier)**
```python
class MyClassifier:
    name = "my_model_v1"
    def diagnose(self, log: dict) -> Diagnosis: ...
```
Run with `REAGENT_CLASSIFIER=my_package.my_module:MyClassifier REAGENT_MODE=ml`.
`log` has exactly the fields in `interfaces.CLASSIFIER_FIELDS` plus `question`. The CSV export has
those same columns, so training and run-time inputs match. Rows are not included in `log`
(extend `classifier_input` if you need result values, and tell the team).
Training labels must come from Teammate 3's injection labels or manual annotation, never from `reference_match` as a feature.

**Teammate 3 (database, injection, benchmark)**
- Set `REAGENT_DB` (or `Config(db_path=...)`). The agent opens it read-only.
- Injector: object with `name` and `__call__(question, sql) -> sql`, passed as `ReAgent(..., injector=)`.
- Benchmark loop: `ReAgent(config).ask(question, reference_sql=...)` per question; compare modes with the same
  questions, injections, model and seed; analyse `logs/runs.jsonl`.
- `validation.py` contains one rule specific to the sample schema (`revenue_definition`) and the
  "revenue" definition in `prompts.py`. Adapt both to the final database.

## Known limitations (state these in the paper)
- Aggregation checks are keyword heuristics: they miss many errors and can raise false alarms.
- An empty result can be correct; the agent still retries, which costs time (see `llm_calls`).
- Local LLM output varies between machines even at temperature 0 with a fixed seed. Record the exact model tag.
- The sample database is tiny and for development only.
