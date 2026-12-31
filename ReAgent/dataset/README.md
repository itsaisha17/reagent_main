# ReAgent Execution-Failure Dataset

A controlled **NL→SQL execution-failure** dataset for evaluating self-healing text-to-SQL
agents. It extends the **Spider 1.0 dev** split with *really executed* failure/recovery
scenarios across seven error categories.

> Every record is traceable to a real execution: the broken query is run through ReAgent's
> read-only SQLite engine and kept only if the engine returns the expected error; the
> corrected query is the Spider gold SQL, re-executed to confirm success. See
> [`REPORT.md`](REPORT.md) for the full research rationale, comparison with Spider/BIRD/
> Spider 2.0, and references.

## Files

| Path | Description |
|---|---|
| `build_dataset.py` | Generates the dataset (executes every candidate query for real) |
| `validate_dataset.py` | Replays and audits the dataset; writes `out/validation_report.json` |
| `make_visuals.py` | Statistics + figures; writes `out/dataset_stats.json`, `out/figures/*.png` |
| `out/execution_dataset.jsonl` | The dataset, one JSON object per line |
| `out/execution_dataset.csv` | Same rows as CSV |
| `out/build_summary.json` | Counts produced by `build_dataset.py` |
| `out/validation_report.json` | Result of `validate_dataset.py` |
| `out/dataset_stats.json` + `out/figures/` | Statistics and charts |
| `_raw/spider/` | Base benchmark (Spider dev question/schema/SQLite files) |

## Build

```bash
# from the ReAgent/ directory, using the project's virtualenv
python dataset/build_dataset.py            # all Spider dev questions (limit 0)
python dataset/build_dataset.py --limit 50 # quick smoke test
python dataset/validate_dataset.py         # audit / replay
python dataset/make_visuals.py             # statistics + figures
```

## Record schema

| Field | Meaning |
|---|---|
| `example_id` | stable id = hash(db_id, question, corruption) |
| `source`, `spider_split` | origin (`spider`, `dev`) |
| `db_id` | Spider database id |
| `question` | natural-language question |
| `database_schema` | `CREATE TABLE` DDL shown to the model |
| `generated_sql` | the SQL that was executed (broken, or gold for `none`) |
| `reference_sql` | Spider gold SQL (ground-truth repair) |
| `corruption` | the transformation applied |
| `execution_status` | real status: `success` / `error` / `timeout` |
| `error_message` | real engine error text |
| `error_category` | one of the seven labels below |
| `error_class` | sqlite3 exception class |
| `execution_time_ms` | measured execution time |
| `result_row_count` | rows returned |
| `result_matches_reference` | did it reproduce the gold result |
| `recovery_action` | the repair operation |
| `corrected_sql` | repaired query (gold), re-executed |
| `final_status` | REAL status of `corrected_sql` |
| `final_matches_reference` | does `corrected_sql` reproduce the gold result |
| `split` | `train` / `validation` / `test` (assigned per database) |

## Error categories

`none`, `syntax_error`, `schema_error`, `type_error`, `timeout`, `logical_error`,
`incomplete_result` — definitions in [`REPORT.md`](REPORT.md) §3.

## License / attribution

Derived from **Spider 1.0** (CC BY-SA 4.0). Keep the same license and cite Spider when using
this dataset (see the BibTeX in [`REPORT.md`](REPORT.md) §7).
