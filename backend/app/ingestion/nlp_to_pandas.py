"""
text-to-pandas fallback: for aggregate/statistical questions over spreadsheet
sources (e.g. "what's the average revenue in Q3?"), we ask Groq to generate
a short pandas snippet against the known dataframe schema, execute it in a
restricted namespace, and return the result to fold back into the answer.
"""
from typing import Dict, Any
import pandas as pd
import re
from ..groq_client import chat_completion

SYSTEM_PROMPT = """You are a data analyst. You are given the schema (column names + dtypes + a few
sample rows) of a pandas DataFrame called `df`. Given a user's question, write
a SINGLE line of pandas code that computes the answer and assigns it to a
variable called `result`. Only use `df`, `pd`. Do not import anything, do not
use eval/exec/os/sys, do not write multiple statements. Return ONLY the code,
no explanation, no markdown fences."""


def _schema_prompt(df: pd.DataFrame) -> str:
    dtypes = "\n".join(f"- {c}: {df[c].dtype}" for c in df.columns)
    sample = df.head(3).to_dict(orient="records")
    return f"Columns and types:\n{dtypes}\n\nSample rows:\n{sample}"


def generate_pandas_code(question: str, df: pd.DataFrame) -> str:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"{_schema_prompt(df)}\n\nQuestion: {question}\nCode:"},
    ]
    code = chat_completion(messages, temperature=0.0)
    code = re.sub(r"^```(python)?|```$", "", code.strip(), flags=re.MULTILINE).strip()
    return code


BANNED = ["import", "os.", "sys.", "open(", "exec(", "eval(", "__", "subprocess"]


def run_pandas_code(code: str, df: pd.DataFrame) -> Any:
    if any(b in code for b in BANNED):
        raise ValueError("Generated code failed safety check.")
    local_ns = {"df": df, "pd": pd}
    exec(code, {"__builtins__": {}}, local_ns)  # noqa: S102 - restricted namespace, single-line generated code
    return local_ns.get("result")


def answer_aggregate_question(question: str, df: pd.DataFrame) -> Dict[str, Any]:
    code = generate_pandas_code(question, df)
    try:
        result = run_pandas_code(code, df)
        return {"ok": True, "code": code, "result": result}
    except Exception as e:
        return {"ok": False, "code": code, "error": str(e)}
