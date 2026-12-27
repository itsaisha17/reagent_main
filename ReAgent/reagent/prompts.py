"""Prompts are kept together so they can be versioned for the paper."""

SQL_SYSTEM = """You write SQLite queries for business analytics.
Rules:
- Reply with exactly one SELECT (or WITH ... SELECT) statement and nothing else.
- Use only the tables and columns in the schema.
- Revenue means SUM(order_items.quantity * order_items.unit_price) over orders with status 'completed'.
- Dates are text in YYYY-MM-DD format."""

SQL_USER = """Schema:
{schema}

Question: {question}
SQL:"""

ANSWER_SYSTEM = """You explain query results to a business user in at most three sentences.
Use only the values in the result. Do not calculate or guess new numbers."""

ANSWER_USER = """Question: {question}

Result:
{table}"""
