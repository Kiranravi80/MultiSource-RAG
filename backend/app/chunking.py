"""
Chunking strategies:
 - recursive/semantic chunking for free text (documents, transcripts, image/video descriptions)
 - row/record-based chunking for tabular data (CSV/XLSX)
 - schema + sample-row chunking for DB sources
"""
from typing import List, Dict, Any
import re

try:
    import tiktoken
    _enc = tiktoken.get_encoding("cl100k_base")

    def token_len(text: str) -> int:
        return len(_enc.encode(text))
except Exception:
    def token_len(text: str) -> int:
        return max(1, len(text) // 4)


def recursive_chunk_text(text: str, chunk_tokens: int = 650, overlap_tokens: int = 100) -> List[str]:
    """Splits on paragraph/sentence boundaries, packing into ~chunk_tokens with overlap."""
    if not text or not text.strip():
        return []

    paragraphs = re.split(r"\n\s*\n", text)
    chunks: List[str] = []
    current = ""

    for para in paragraphs:
        para = para.strip()
        if not para:
            continue
        candidate = (current + "\n\n" + para).strip() if current else para
        if token_len(candidate) <= chunk_tokens:
            current = candidate
        else:
            if current:
                chunks.append(current)
            # if a single paragraph is itself too big, split by sentences
            if token_len(para) > chunk_tokens:
                sentences = re.split(r"(?<=[.!?])\s+", para)
                buf = ""
                for s in sentences:
                    cand2 = (buf + " " + s).strip() if buf else s
                    if token_len(cand2) <= chunk_tokens:
                        buf = cand2
                    else:
                        if buf:
                            chunks.append(buf)
                        buf = s
                current = buf
            else:
                current = para

    if current:
        chunks.append(current)

    if overlap_tokens > 0 and len(chunks) > 1:
        overlapped = []
        for i, c in enumerate(chunks):
            if i == 0:
                overlapped.append(c)
                continue
            prev = chunks[i - 1]
            prev_words = prev.split()
            overlap_words = prev_words[-min(len(prev_words), overlap_tokens):]
            overlapped.append(" ".join(overlap_words) + "\n\n" + c)
        chunks = overlapped

    return chunks


def chunk_rows(rows: List[Dict[str, Any]], sheet_name: str = None, rows_per_chunk: int = 15) -> List[Dict]:
    """Groups tabular rows into chunks; returns list of {text, metadata}."""
    chunks = []
    for i in range(0, len(rows), rows_per_chunk):
        batch = rows[i : i + rows_per_chunk]
        lines = []
        for r in batch:
            line = ", ".join(f"{k}={v}" for k, v in r.items())
            lines.append(line)
        text = f"Sheet: {sheet_name}\n" if sheet_name else ""
        text += "\n".join(lines)
        chunks.append({
            "text": text,
            "metadata": {
                "sheet": sheet_name,
                "row_start": i + 1,
                "row_end": i + len(batch),
            },
        })
    return chunks


def chunk_db_schema(schema_info: Dict[str, Any]) -> List[Dict]:
    """schema_info = {table_name: {columns: [...], sample_rows: [...]}}"""
    chunks = []
    for table, info in schema_info.items():
        cols = ", ".join(f"{c['name']} ({c['type']})" for c in info.get("columns", []))
        text = f"Table: {table}\nColumns: {cols}\n"
        sample = info.get("sample_rows", [])
        if sample:
            text += "Sample rows:\n"
            for row in sample[:5]:
                text += " - " + ", ".join(f"{k}={v}" for k, v in row.items()) + "\n"
        chunks.append({"text": text, "metadata": {"table": table}})
    return chunks
