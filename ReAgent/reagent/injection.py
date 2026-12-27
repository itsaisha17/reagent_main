"""STARTER failure injectors so recovery can be tried today. Teammate 3 owns the real
injection design (more varied, realistic and labelled); replace or extend these.

An injector takes (question, sql) and returns a damaged sql. It is applied once, to the
first query the LLM writes, so every mode starts from the same damaged query.
"""
import re

SLOW = "WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM c) SELECT COUNT(*) FROM c"


class _Injector:
    def __init__(self, name, fn):
        self.name, self.fn = name, fn

    def __call__(self, question: str, sql: str) -> str:
        return self.fn(sql)


INJECTORS = {
    "syntax": _Injector("syntax", lambda s: re.sub(r"\bSELECT\b", "SELEC", s, count=1, flags=re.I)),
    "schema": _Injector("schema", lambda s: re.sub(r"(\bFROM\s+)(\w+)", r"\1\2_tbl", s, count=1, flags=re.I)),
    "timeout": _Injector("timeout", lambda s: SLOW),
    "incomplete": _Injector("incomplete", lambda s: f"SELECT * FROM ({s.rstrip().rstrip(';')}) WHERE 1=0"),
    "aggregation": _Injector("aggregation", lambda s: re.sub(r"\bSUM\s*\(", "AVG(", s, count=1, flags=re.I)),
}
