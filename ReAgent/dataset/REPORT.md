# ReAgent — Dataset Research, Collection and Preparation

Research report for **ReAgent: A Self-Healing AI Agent for Natural Language-to-SQL**.

This document answers the seven questions of the dataset task: a comparative review of the
existing benchmarks (§1), the gap they leave for a *self-healing* agent (§2), the custom
execution dataset we build to close that gap (§3–§4), how it is prepared and validated
(§5), its research contribution and related work (§6), and the references (§7).

All numbers below are taken from the official dataset pages and papers (links in §7).

---

## 1. Comparative review of existing Text-to-SQL datasets

### 1.1 Spider 1.0 (Yale, EMNLP 2018)

| Property | Value |
|---|---|
| Size | 10,181 natural-language questions, 5,693 unique SQL queries |
| Databases | 200 SQLite databases, 138 domains, multiple tables + foreign keys |
| Splits | train 7,000 · dev 1,034 · test 2,147 (databases are disjoint across splits) |
| Fields | `question`, `query` (gold SQL), `db_id`; plus `tables.json` (schema with column types, primary/foreign keys) and an SQLite `.db` per `db_id`; `dev_gold.sql` holds the gold SQL for dev |
| Format | JSON (questions) + JSON (schema) + SQLite binaries |
| License | CC BY-SA 4.0 |
| Download | <https://yale-lily.github.io/spider>, code <https://github.com/taoyds/spider> |
| Advantages | Fully open, real executable SQLite files, gold SQL, cross-domain, the standard split used by almost all prior work — directly reusable for execution experiments |
| Limitations | Small/clean schemas, no execution errors, no recovery traces, single SQL dialect (SQLite), questions are mostly single-hop |

### 1.2 BIRD (Alibaba, NeurIPS 2023)

| Property | Value |
|---|---|
| Size | 12,751 unique question–SQL pairs |
| Databases | 95 large databases, 33.4 GB total, 37+ professional domains |
| Splits | train 9,428 · dev 1,534 · test 1,789 |
| Fields | `question_id`, `db_id`, `question`, `evidence` (external knowledge hint), `SQL`, `difficulty` |
| Format | JSON + large SQLite/DB files + database descriptions |
| License | CC BY-SA 4.0 |
| Download | <https://bird-bench.github.io/> (train/dev zips), code <https://github.com/AlibabaResearch/DAMO-ConvAI> |
| Advantages | Realistic, big databases; dirty values; external `evidence`; execution-accuracy metric; difficulty labels |
| Limitations | 33.4 GB makes local reproduction heavier; still **no** recorded execution failures or repair traces |

### 1.3 Spider 2.0 (XLANG, ICLR 2025 Oral)

| Property | Value |
|---|---|
| Size | 632 real-world enterprise text-to-SQL workflow problems |
| Variants | **Lite** 547 (BigQuery 214, Snowflake 198, SQLite 135) · **Snow** 547 (Snowflake) · **DBT** 68 (DuckDB/DBT) |
| Databases | Enterprise systems, often **>1,000 columns** (some tasks >3,000) |
| Fields | Task instructions, project/repo context, database metadata & documentation, gold queries |
| Format | JSON task files + hosted databases (BigQuery/Snowflake) or repo (DBT) |
| License | Code repository MIT; databases are gated host-side (BigQuery/Snowflake accounts) |
| Download | <https://spider2-sql.github.io/>, code <https://github.com/xlang-ai/Spider2> |
| Advantages | The most realistic; multi-dialect; long context; **agentic** and *executes* queries, so it already rewards iterating on execution feedback |
| Limitations | Databases gated behind paid/authenticated cloud warehouses; huge schemas; not a drop-in local benchmark; still does not publish labelled failure→recovery traces |

### 1.4 Summary comparison

| Feature | Spider 1.0 | BIRD | Spider 2.0 |
|---|---|---|---|
| Question–SQL pairs | 10,181 | 12,751 | 632 |
| Databases | 200 | 95 | enterprise (BigQuery/Snowflake/DuckDB) |
| Local SQLite available | ✅ | ✅ (large) | ⚠️ partly (Lite has 135 SQLite) |
| Gold SQL | ✅ | ✅ | ✅ |
| Execution errors annotated | ❌ | ❌ | ❌ |
| Recovery / repair traces | ❌ | ❌ | ❌ |
| License openness | CC BY-SA 4.0 | CC BY-SA 4.0 | MIT repo / gated DBs |

---

## 2. Dataset gap: what a *self-healing* agent needs but no benchmark provides

ReAgent is not only a generator — it must **detect an execution failure and recover from it**.
We checked what each benchmark ships in terms of *failure* information:

| Information need | Spider 1.0 | BIRD | Spider 2.0 | BIRD-CRITIC 1.0 |
|---|---|---|---|---|
| SQL syntax errors | ❌ | ❌ | ❌ | ✅ (as broken input) |
| Schema errors (wrong table/column) | ❌ | ❌ | ❌ | ✅ |
| Execution / runtime errors | ❌ | ❌ | ❌ | ✅ |
| Timeout errors | ❌ | ❌ | ❌ | ❌ |
| Logical errors (runs but wrong answer) | ❌ | ❌ | ❌ | partly |
| Recovery attempt (broken→fixed SQL pair) | ❌ | ❌ | ❌ | ✅ |
| Successful-recovery *outcome* label | ❌ | ❌ | ❌ | ✅ |
| Runtime **error message** + **error category** | ❌ | ❌ | ❌ | test-only, not in train |
| Execution time per attempt | ❌ | ❌ | ❌ | ❌ |

**Finding.** None of the three generation benchmarks ship execution failures or recovery
traces — they assume the model produces a correct query. The closest related resource is
**BIRD-CRITIC 1.0**, which frames *broken-SQL→fix* as a task, but it does **not** release a
labelled *training* set of runtime errors with messages, execution times, or timeout cases.

**Missing information we must generate ourselves:** a record that couples
(question + schema + a *really executed* broken SQL + the engine's real error text + an
error category + execution time + a recovery action + the corrected SQL + the real final
status). This is exactly the object ReAgent's recovery loop produces at runtime, so the
dataset also becomes a faithful offline evaluation corpus for the agent.

---

## 3. The custom ReAgent Execution-Failure Dataset

**Base benchmark:** Spider 1.0 **dev** split (1,034 questions over the 20 dev databases,
138 domains), chosen over BIRD/Spider 2.0 because it is fully open, ships real `.sqlite`
files and gold SQL, and is small enough to execute every scenario locally.

**Generation principle — nothing is fabricated.** For every scenario the corrupted query is
run through ReAgent's own read-only engine (`reagent.database.execute_query`) and kept
**only if the engine returns exactly the expected status and error text**. The corrected
query is the Spider gold SQL, re-executed to confirm success; `final_status` is that real
result. A full replay audit is in §5.

**Categories covered (matching the task list):**

| # | Category (`error_category`) | How it is produced | Expected engine behaviour |
|---|---|---|---|
| 1 | `none` | gold query executed as-is | `success`, result = reference |
| 2 | `syntax_error` | `SELECT→SELEC`, `FROM→FORM`, `WHERE→WHER`, dangling keyword, unbalanced paren | `error`, "syntax error" |
| 3 | `schema_error` | rename one table/column → `_x` | `error`, "no such table"/"no such column" |
| 4 | `type_error` | `LIMIT n`→`LIMIT 'x'`, append `LIMIT 'x'` / `OFFSET 'x'` | `error`, "datatype mismatch" |
| 5 | `timeout` | runaway recursive CTE cross-joined with the question's query | `timeout` (real abort) |
| 6 | `logical_error` | flip `>`/`<`, swap `MAX/MIN/SUM/AVG`, drop `WHERE` — kept only if it **executes but differs from gold** | `success`, result ≠ reference |
| 7 | `incomplete_result` | wrap the query in `... WHERE 1=0` — kept only if it returns 0 rows while gold has rows | `success`, empty result ≠ reference |

Each question therefore yields up to ~7 records, one per category, each with its own
**real** error message, error class, execution time and row count.

### 3.1 Generated dataset (this build)

Produced by `python dataset/build_dataset.py` over all 1,034 Spider dev questions
(see `dataset/out/build_summary.json` and `dataset/out/dataset_stats.json`):

- **6,689 records** in total across **20 databases** and **1,034 unique questions**
  (no gold query failed to execute; 0 duplicates dropped).

| Category | Records | Share |
|---|---:|---:|
| `none` | 1,034 | 15.5% |
| `syntax_error` | 1,034 | 15.5% |
| `schema_error` | 1,034 | 15.5% |
| `type_error` | 1,034 | 15.5% |
| `timeout` | 985 | 14.7% |
| `incomplete_result` | 985 | 14.7% |
| `logical_error` | 583 | 8.7% |

`logical_error` is smaller by construction: it is kept only when a semantic corruption
still *executes* but returns a **different** result than gold, which is not always possible.

| Split | Databases | Records |
|---|---:|---:|
| train | 15 | 4,873 |
| validation | 2 | 564 |
| test | 3 | 1,252 |

Splits are assigned per database (`md5(db_id)`), so no database — and therefore no question
or schema — is shared between splits.

---

## 4. Dataset structure

`dataset/out/execution_dataset.jsonl` (one JSON object per line) and
`dataset/out/execution_dataset.csv` (same rows, flattened). Fields:

| Field | Meaning |
|---|---|
| `example_id` | stable hash of (db_id, question, corruption) |
| `source` / `spider_split` | origin (`spider`) and split the question came from (`dev`) |
| `db_id` | Spider database id |
| `question` | natural-language question |
| `database_schema` | `CREATE TABLE` statements shown to the model |
| `generated_sql` | the query that was actually executed (broken, or gold for `none`) |
| `reference_sql` | Spider gold SQL = the ground-truth repair |
| `corruption` | the human-readable transformation applied |
| `execution_status` | real status: `success` / `error` / `timeout` |
| `error_message` | real engine error text (e.g. `OperationalError: no such column: amount`) |
| `error_category` | one of the seven labels above |
| `error_class` | sqlite3 exception class extracted from the message |
| `execution_time_ms` | measured execution time of `generated_sql` |
| `result_row_count` | rows returned by `generated_sql` |
| `result_matches_reference` | did `generated_sql` reproduce the gold result (True/False/None) |
| `recovery_action` | the repair operation (e.g. `correct_column_name`, `restore_filter_clause`) |
| `corrected_sql` | the repaired query (gold), re-executed → see `final_status` |
| `final_status` | REAL status of running `corrected_sql` (must be `success`) |
| `final_matches_reference` | does `corrected_sql` reproduce the gold result |
| `split` | `train` / `validation` / `test`, assigned per **database** (see §5) |

---

## 5. Preparation and validation

Implemented in `dataset/validate_dataset.py`; the machine-readable result is
`dataset/out/validation_report.json`. Checks performed on every record:

1. **Structure** — every required field present and non-empty.
2. **De-duplication** — no repeated `example_id` and no repeated full rows.
3. **Replay / traceability** — `generated_sql` is re-executed against its database and the
   recorded `execution_status` must reproduce; `corrected_sql` is re-executed and must
   succeed (`final_status = success`). This is what keeps every record traceable to a real
   execution rather than a hand-written error string.
4. **Label correctness** — `error_category` must agree with the observed engine behaviour
   (e.g. `type_error` ⟺ "datatype mismatch"; `logical_error`/`incomplete_result` ⟺ runs but
   differs from gold).
5. **Balance** — per-category and per-split counts are reported and a balance ratio
   (`min/max` category share) is computed so under-represented categories are visible.
6. **No leakage** — the split is derived from `md5(db_id)`, so a database appears in exactly
   one of train/validation/test; the validator asserts no `db_id` spans two splits.

Statistics and figures are produced by `dataset/make_visuals.py`
(`dataset/out/dataset_stats.json` + `dataset/out/figures/*.png`).

### 5.1 Final audit result

`python dataset/validate_dataset.py` over all **6,689** records
(`dataset/out/validation_report.json`):

| Check | Result |
|---|---|
| Missing-field rows | 0 |
| Duplicate `example_id` | 0 |
| Duplicate full rows | 0 |
| Replays checked (`generated_sql` re-executed) | 6,689 |
| Replay status failures | 0 |
| Label mismatches | 0 |
| Corrected queries not succeeding | 0 |
| Split leaks (a `db_id` in >1 split) | 0 |
| Category balance ratio (min/max share) | 0.564 |

**Result: PASS — every record is traceable and consistent.** Each `generated_sql`
reproduces its recorded `execution_status` and `error_category`, every `corrected_sql`
executes successfully, and no database appears in more than one split.

> Note on the `timeout` label: the engine aborts a runaway query with a progress handler,
> which SQLite reports as `OperationalError: interrupted`; whether the engine classifies
> that as `timeout` or `error` is a wall-clock race. The validator therefore accepts either
> for the `timeout` category (all such queries are infinite recursions by construction).

---

## 6. Research-paper contribution and related work

**How the dataset supports the research goals.**

- **SQL error detection** — every row is a labelled (failing SQL, real error message,
  error category) triple, i.e. supervised data for a detector/classifier (ReAgent's
  `ml` mode) trained *without* ever seeing the answer as a feature.
- **Automatic query correction** — each row pairs a broken SQL with its gold repair,
  enabling execution-matched evaluation of repair quality.
- **Self-healing agents** — the records mirror the exact state ReAgent's graph transitions
  on (`execute → validate → diagnose → repair`), so the dataset can evaluate the loop
  offline and reproducibly, independent of a live model.
- **Retry & recovery mechanisms** — execution time, row counts and success/failure of the
  repair let us measure retry cost and first-attempt recovery rate.
- **Execution-based query validation** — because both the broken and the corrected query are
  *really* executed, correctness is judged by result equivalence (`matches_reference`), not
  by string match, which is the stronger, execution-accuracy standard used by BIRD.

**What makes our methodology different.** Prior work either (a) benchmarks *generation*
(Spider/BIRD/Spider 2.0 — correct query expected), or (b) treats repair as a pure
*question→broken-SQL→fixed-SQL* text task (BIRD-CRITIC) without the runtime error signal.
ReAgent's dataset is the first we are aware of that (i) **derives every failure from a real
execution of a real engine** (read-only SQLite with a genuine timeout), (ii) records the
**runtime error message, class, category, execution time and row count**, and (iii) covers
the **timeout** and **silent logical** failure modes that text-only repair datasets omit.
It is therefore an *execution-failure* corpus, complementary to the generation benchmarks.

**Related work surveyed** (full references in §7): Spider, BIRD, Spider 2.0, BIRD-CRITIC,
DIN-SQL, MAC-SQL, CHASE-SQL, CHESS, MAGIC (self-correction), MAPLE/MapleRepair (execution-
guided *repair*, showing naive LLM repair fixes only a minority of failures and can add new
bugs), SQLENS (error semantics), SafeQL (execution-guided verification), PICARD and
Execution-Guided Decoding (constrained decoding), Self-Refine / Self-Debugging / Reflexion
(iterative self-repair), and Dr.Spider (robustness perturbations).

---

## 7. References

```bibtex
@inproceedings{yu2018spider,
  title     = {Spider: A Large-Scale Human-Labeled Dataset for Complex and Cross-Domain
               Semantic Parsing and Text-to-SQL Task},
  author    = {Yu, Tao and Zhang, Rui and Yang, Kai and Yasunaga, Michihiro and Wang, Dongxu
               and Li, Zifan and Ma, James and Li, Irene and Yao, Qingning and Roman, Shanelle
               and Zhang, Zilin and Radev, Dragomir},
  booktitle = {EMNLP},
  year      = {2018},
  url       = {https://arxiv.org/abs/1809.08887}
}

@inproceedings{li2023bird,
  title     = {BIRD: A Big Bench for Large-Scale Database Grounded Text-to-SQL Evaluation},
  author    = {Li, Jinyang and Hui, Binyuan and Qu, Ge and Yang, Jiaxi and Li, Binhua and
               Li, Bowen and Wang, Bailin and Qin, Bowen and Geng, Ruiying and Huo, Nan and
               others},
  booktitle = {NeurIPS Datasets and Benchmarks},
  year      = {2023},
  url       = {https://arxiv.org/abs/2305.03111}
}

@inproceedings{lei2024spider2,
  title     = {Spider 2.0: Evaluating Language Models on Real-World Enterprise Text-to-SQL
               Workflows},
  author    = {Lei, Fangyu and Chen, Jixuan and Ye, Yuxiao and Cao, Ruisheng and others},
  booktitle = {ICLR (Oral)},
  year      = {2025},
  url       = {https://arxiv.org/abs/2411.07763}
}

@misc{birdcritic2025,
  title  = {BIRD-CRITIC 1.0: A Benchmark for SQL Query Debugging},
  year   = {2025},
  url    = {https://bird-critic.github.io/}
}

@inproceedings{pourreza2023dinsql,
  title     = {DIN-SQL: Decomposed In-Context Learning of Text-to-SQL with Self-Correction},
  author    = {Pourreza, Mohammadreza and Rafiei, Davood},
  booktitle = {NeurIPS},
  year      = {2023},
  url       = {https://arxiv.org/abs/2304.11015}
}

@inproceedings{wang2023macsql,
  title     = {MAC-SQL: A Multi-Agent Collaborative Framework for Text-to-SQL},
  author    = {Wang, Bing and Ren, Changyu and Yang, Jian and Liang, Xiaodan and Bai, Jiaqi
               and Chai, Linzheng and Zhao, Zhao and Zhang, Yifan and Qian, Zhexu and Nan,
               Qingyu and others},
  booktitle = {COLING},
  year      = {2025},
  url       = {https://arxiv.org/abs/2312.11242}
}

@article{askari2024magic,
  title   = {MAGIC: Generating Self-Correction Guideline for In-Context Text-to-SQL},
  author  = {Askari, Arian and Poelitz, Christian and Tang, Xinye and others},
  journal = {arXiv:2406.12692},
  year    = {2024},
  url     = {https://arxiv.org/abs/2406.12692}
}

@article{maple2025repair,
  title   = {MAPLE: Execution-Guided Repair of Text-to-SQL Queries},
  journal = {arXiv / FSE},
  year    = {2025},
  url     = {https://arxiv.org/abs/2504.09333}
}

@article{chen2025sqlens,
  title   = {SQLENS: An End-to-End Framework for Error Detection and Correction of Text-to-SQL},
  journal = {arXiv:2506.04489},
  year    = {2025},
  url     = {https://arxiv.org/abs/2506.04489}
}

@article{safeql2025,
  title   = {SafeQL: Execution-Guided Verification and Correction of Text-to-SQL},
  journal = {PVLDB},
  year    = {2026}
}

@inproceedings{scholak2021picard,
  title     = {PICARD: Parsing Incrementally for Constrained Auto-Regressive Decoding},
  author    = {Scholak, Torsten and Schucher, Nathan and Bahdanau, Dzmitry},
  booktitle = {EMNLP},
  year      = {2021},
  url       = {https://arxiv.org/abs/2109.05093}
}

@inproceedings{wang2018execguided,
  title     = {Execution-Guided Neural Program Decoding},
  author    = {Wang, Chenglong and Brockschmidt, Marc and Singh, Rishabh},
  booktitle = {ICLR Workshop},
  year      = {2018},
  url       = {https://arxiv.org/abs/1802.02353}
}

@incollection{madaan2023selfrefine,
  title     = {Self-Refine: Iterative Refinement with Self-Feedback},
  author    = {Madaan, Aman and Tandon, Niket and Gupta, Prakhar and others},
  booktitle = {NeurIPS},
  year      = {2023},
  url       = {https://arxiv.org/abs/2303.17651}
}

@article{chen2023selfdebug,
  title   = {Teaching Large Language Models to Self-Debug},
  author  = {Chen, Xinyun and Lin, Maxwell and Sch{\"a}rli, Nathanael and Zhou, Denny},
  journal = {arXiv:2304.05128},
  year    = {2023},
  url     = {https://arxiv.org/abs/2304.05128}
}

@article{shinn2023reflexion,
  title   = {Reflexion: Language Agents with Verbal Reinforcement Learning},
  author  = {Shinn, Noah and Cassano, Federico and Gopinath, Ashwin and Narasimhan, Karthik
             and Yao, Shunyu},
  journal = {NeurIPS},
  year    = {2023},
  url     = {https://arxiv.org/abs/2303.11366}
}

@article{ma2023drspider,
  title   = {Dr.Spider: A Diagnostic Evaluation Benchmark towards Robust Text-to-SQL},
  author  = {Ma, Pingchuan and Wang, Shuai and Zhang, Rui and others},
  journal = {EMNLP},
  year    = {2023},
  url     = {https://arxiv.org/abs/2301.08881}
}
```

### Dataset and code links

- Spider 1.0 — <https://yale-lily.github.io/spider> · code <https://github.com/taoyds/spider>
- BIRD — <https://bird-bench.github.io/> · code <https://github.com/AlibabaResearch/DAMO-ConvAI>
- BIRD-CRITIC 1.0 — <https://bird-critic.github.io/>
- Spider 2.0 — <https://spider2-sql.github.io/> · code <https://github.com/xlang-ai/Spider2>

> **Attribution.** The base questions, schemas and gold SQL come from Spider 1.0 (CC BY-SA
> 4.0). The custom dataset is a derivative work; keep the same license and cite Spider.
