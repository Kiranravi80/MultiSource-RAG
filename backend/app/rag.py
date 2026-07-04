"""
Core RAG orchestration for the /chat endpoint:
 1. Classify the question as structured (needs SQL over a connected DB
    source, or aggregate/stat over a spreadsheet source) vs semantic
    (needs vector search over documents/transcripts/etc).
 2. Retrieve accordingly (hybrid vector+keyword search across the chat's
    chunks, and/or run generated SQL / pandas code against live sources).
 3. Build a grounded prompt (system instructions + retrieved context +
    rolling memory) and stream the Groq completion back.
"""
from typing import Dict, List, AsyncGenerator, Any
import os
import glob
import pandas as pd

from .embeddings import embed_query
from .vector_store import hybrid_search
from .db import sources_col
from .groq_client import chat_completion_stream, chat_completion
from .memory import get_context_messages
from .ingestion import databases as db_ingest
from .ingestion import nlp_to_pandas

SYSTEM_PROMPT = """You are a helpful assistant answering questions ONLY using the retrieved
context and conversation memory provided below. Rules:
- Cite the source filename and location (page/slide/sheet/row/timestamp) for every
  factual claim, using the format [filename, location] right after the claim.
- If the retrieved context and memory do not contain the answer, say plainly:
  "I don't have that information in the uploaded sources." Do not make anything up.
- If structured query results (SQL or pandas) are included below, treat them as
  ground truth and cite the source they came from (e.g. the database or spreadsheet name).
- Be concise and direct.
"""

STRUCTURED_CLASSIFIER_PROMPT = """Classify the user's question as one of:
- "sql" if it requires querying a connected relational database (aggregate, filter, join, lookup on DB tables)
- "pandas" if it requires an aggregate/statistical computation over a spreadsheet (sum, average, count, max, min, group by, etc.)
- "semantic" if it's a general question answerable by searching document text/transcripts
Respond with exactly one word: sql, pandas, or semantic."""


async def classify_question(question: str, has_db_source: bool, has_sheet_source: bool) -> str:
    if not has_db_source and not has_sheet_source:
        return "semantic"
    messages = [
        {"role": "system", "content": STRUCTURED_CLASSIFIER_PROMPT},
        {"role": "user", "content": question},
    ]
    try:
        label = chat_completion(messages, temperature=0.0).strip().lower()
    except Exception:
        return "semantic"
    if "sql" in label and has_db_source:
        return "sql"
    if "pandas" in label and has_sheet_source:
        return "pandas"
    return "semantic"


async def get_chat_sources(chat_id: str) -> List[Dict]:
    cursor = sources_col.find({"chat_id": chat_id, "status": "ready"})
    return await cursor.to_list(length=1000)


def _load_sheet_dataframe(source: Dict) -> pd.DataFrame:
    cache_dir = source.get("extra", {}).get("cache_dir")
    if not cache_dir or not os.path.isdir(cache_dir):
        return None
    files = glob.glob(os.path.join(cache_dir, "*.pkl"))
    if not files:
        return None
    # merge all sheets if multiple, else just the one
    dfs = [pd.read_pickle(f) for f in files]
    return dfs[0] if len(dfs) == 1 else pd.concat(dfs, ignore_index=True)


async def build_structured_context(chat_id: str, question: str, sources: List[Dict]) -> (str, List[Dict]):
    """Attempts SQL and/or pandas structured answers; returns (context_text, cited_sources)."""
    db_sources = [s for s in sources if s["type"].endswith("_db") or s["type"] == "sqlite_file"]
    sheet_sources = [s for s in sources if s["type"] in ("csv", "xlsx")]

    context_parts = []
    cited = []

    label = await classify_question(question, bool(db_sources), bool(sheet_sources))

    if label == "sql" and db_sources:
        for s in db_sources:
            extra = s.get("extra", {})
            conn_str = extra.get("connection_string")
            schema = extra.get("schema", {})
            if not conn_str:
                continue
            result = db_ingest.answer_via_text_to_sql(question, schema, conn_str, extra.get("dialect", "sqlite"))
            if result["ok"]:
                context_parts.append(
                    f"[Structured query on '{s['filename']}']\nSQL: {result['sql']}\nResult: {result['rows'][:50]}"
                )
                cited.append({"source_id": s["source_id"], "filename": s["filename"], "location": f"SQL: {result['sql'][:80]}"})
            else:
                context_parts.append(f"[SQL attempt on '{s['filename']}' failed: {result['error']}]")

    elif label == "pandas" and sheet_sources:
        for s in sheet_sources:
            df = _load_sheet_dataframe(s)
            if df is None:
                continue
            result = nlp_to_pandas.answer_aggregate_question(question, df)
            if result["ok"]:
                context_parts.append(
                    f"[Aggregate computation on '{s['filename']}']\nCode: {result['code']}\nResult: {result['result']}"
                )
                cited.append({"source_id": s["source_id"], "filename": s["filename"], "location": f"computed: {result['code'][:80]}"})
            else:
                context_parts.append(f"[Pandas attempt on '{s['filename']}' failed: {result['error']}]")

    return "\n\n".join(context_parts), cited


def _location_str(chunk: Dict) -> str:
    meta = chunk.get("metadata", {})
    if "page" in meta:
        return f"page {meta['page']}"
    if "slide" in meta:
        return f"slide {meta['slide']}"
    if "sheet" in meta:
        rs, re_ = meta.get("row_start"), meta.get("row_end")
        return f"sheet '{meta['sheet']}' rows {rs}-{re_}"
    if "timestamp" in meta:
        return f"timestamp {meta['timestamp']}"
    if "table" in meta:
        return f"table '{meta['table']}'"
    return ""


async def build_semantic_context(chat_id: str, question: str) -> (str, List[Dict]):
    query_emb = embed_query(question)
    results = await hybrid_search(chat_id, question, query_emb, top_k=6)
    if not results:
        return "", []

    context_parts = []
    cited = []
    for r in results:
        loc = _location_str(r)
        context_parts.append(f"[Source: {r['filename']}{', ' + loc if loc else ''}]\n{r['chunk_text']}")
        cited.append({"source_id": r["source_id"], "filename": r["filename"], "location": loc})
    return "\n\n---\n\n".join(context_parts), cited


async def answer_question_stream(chat_id: str, question: str) -> AsyncGenerator[Dict[str, Any], None]:
    """Yields dicts: {"type": "token", "content": str} then finally
    {"type": "done", "cited_sources": [...]}"""
    sources = await get_chat_sources(chat_id)

    structured_context, structured_cited = "", []
    if sources:
        structured_context, structured_cited = await build_structured_context(chat_id, question, sources)

    semantic_context, semantic_cited = await build_semantic_context(chat_id, question)

    combined_context = "\n\n".join(p for p in [structured_context, semantic_context] if p)
    all_cited = structured_cited + semantic_cited

    memory_messages = await get_context_messages(chat_id)

    if not combined_context.strip() and not sources:
        combined_context = "(No sources have been added to this chat yet.)"

    user_turn = f"Retrieved context:\n{combined_context}\n\nUser question: {question}"

    messages = [{"role": "system", "content": SYSTEM_PROMPT}] + memory_messages + [{"role": "user", "content": user_turn}]

    full_response = ""
    async for token in chat_completion_stream(messages):
        full_response += token
        yield {"type": "token", "content": token}

    # de-dupe cited sources by (source_id, location)
    seen = set()
    deduped = []
    for c in all_cited:
        key = (c["source_id"], c.get("location"))
        if key not in seen:
            seen.add(key)
            deduped.append(c)

    yield {"type": "done", "cited_sources": deduped, "full_response": full_response}
