"""
External database sources (SQLite / Postgres / MySQL) via a connection
string. We NEVER mirror the external DB's actual data into Mongo — only:
  - the introspected schema (tables/columns/types)
  - a handful of sample rows per table (for LLM context)
  - a log of generated SQL queries (for auditability)

At query time, natural-language questions are routed through a text-to-SQL
step (Groq LLM) that generates a READ-ONLY SQL query, which is executed
against the live external DB via SQLAlchemy, and the result is folded into
the chat answer.
"""
from typing import Dict, List, Any
from sqlalchemy import create_engine, inspect, text
import re

from ..groq_client import chat_completion

READ_ONLY_PATTERN = re.compile(r"^\s*(SELECT|WITH)\b", re.IGNORECASE)
FORBIDDEN = re.compile(r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|GRANT|REVOKE|ATTACH)\b", re.IGNORECASE)


def get_engine(connection_string: str):
    return create_engine(connection_string, pool_pre_ping=True)


def introspect_schema(connection_string: str, max_sample_rows: int = 5) -> Dict[str, Any]:
    engine = get_engine(connection_string)
    inspector = inspect(engine)
    schema_info = {}
    with engine.connect() as conn:
        for table_name in inspector.get_table_names():
            columns = [{"name": c["name"], "type": str(c["type"])} for c in inspector.get_columns(table_name)]
            sample_rows = []
            try:
                result = conn.execute(text(f"SELECT * FROM {table_name} LIMIT {max_sample_rows}"))
                sample_rows = [dict(row._mapping) for row in result]
            except Exception:
                pass
            schema_info[table_name] = {"columns": columns, "sample_rows": sample_rows}
    engine.dispose()
    return schema_info


def is_read_only(sql: str) -> bool:
    return bool(READ_ONLY_PATTERN.match(sql.strip())) and not FORBIDDEN.search(sql)


TEXT_TO_SQL_SYSTEM = """You are a SQL generation assistant. You are given a database schema
(tables, columns, types, and sample rows). Given a natural-language question,
write a single READ-ONLY SQL query (SELECT or WITH...SELECT only — never
INSERT/UPDATE/DELETE/DROP/ALTER/CREATE) that answers it. Return ONLY the SQL,
no explanation, no markdown fences, no trailing semicolon issues."""


def schema_to_prompt(schema_info: Dict[str, Any]) -> str:
    parts = []
    for table, info in schema_info.items():
        cols = ", ".join(f"{c['name']} ({c['type']})" for c in info["columns"])
        parts.append(f"Table {table}: {cols}")
    return "\n".join(parts)


def generate_sql(question: str, schema_info: Dict[str, Any], dialect: str) -> str:
    prompt = f"Dialect: {dialect}\nSchema:\n{schema_to_prompt(schema_info)}\n\nQuestion: {question}\nSQL:"
    messages = [
        {"role": "system", "content": TEXT_TO_SQL_SYSTEM},
        {"role": "user", "content": prompt},
    ]
    sql = chat_completion(messages, temperature=0.0)
    sql = re.sub(r"^```(sql)?|```$", "", sql.strip(), flags=re.MULTILINE).strip().rstrip(";")
    return sql


def execute_readonly_query(connection_string: str, sql: str, limit_rows: int = 200) -> List[Dict]:
    if not is_read_only(sql):
        raise ValueError("Generated query was not read-only; refusing to execute.")
    engine = get_engine(connection_string)
    try:
        with engine.connect() as conn:
            result = conn.execute(text(sql))
            rows = [dict(row._mapping) for row in result.fetchmany(limit_rows)]
        return rows
    finally:
        engine.dispose()


def answer_via_text_to_sql(question: str, schema_info: Dict[str, Any], connection_string: str, dialect: str) -> Dict[str, Any]:
    sql = generate_sql(question, schema_info, dialect)
    try:
        rows = execute_readonly_query(connection_string, sql)
        return {"ok": True, "sql": sql, "rows": rows}
    except Exception as e:
        return {"ok": False, "sql": sql, "error": str(e)}
