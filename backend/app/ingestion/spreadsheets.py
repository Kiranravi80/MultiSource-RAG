"""
XLSX / CSV ingestion. Parses into structured rows for both:
 - semantic chunk retrieval (row-batches embedded as text)
 - aggregate/statistical queries via a text-to-pandas fallback (see nlp_to_pandas.py)

The parsed dataframe(s) are cached on disk (per source) so numeric/aggregate
questions can be answered by generating pandas code against the *real* data,
not just retrieved text chunks.
"""
from typing import Dict, List
import io
import pandas as pd


def parse_csv(content: bytes) -> Dict[str, pd.DataFrame]:
    df = pd.read_csv(io.BytesIO(content))
    return {"Sheet1": df}


def parse_xlsx(content: bytes) -> Dict[str, pd.DataFrame]:
    xls = pd.ExcelFile(io.BytesIO(content))
    sheets = {}
    for name in xls.sheet_names:
        sheets[name] = xls.parse(name)
    return sheets


def dataframe_to_chunk_dicts(sheets: Dict[str, pd.DataFrame], rows_per_chunk: int = 15) -> List[Dict]:
    from ..chunking import chunk_rows
    chunks = []
    for sheet_name, df in sheets.items():
        df = df.fillna("")
        records = df.to_dict(orient="records")
        chunks.extend(chunk_rows(records, sheet_name=sheet_name, rows_per_chunk=rows_per_chunk))
    return chunks
