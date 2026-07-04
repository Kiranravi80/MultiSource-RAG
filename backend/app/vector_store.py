"""
Vector storage/search on the `chunks` collection using MongoDB Atlas Vector
Search ($vectorSearch aggregation stage). Falls back to brute-force cosine
similarity in Python if Atlas Vector Search isn't available (e.g. local
mongod during dev) so the app still works end-to-end without Atlas.

To use real Atlas Vector Search in production you must create the index once
(see scripts/create_vector_index.py) named VECTOR_INDEX_NAME below.
"""
from typing import List, Dict, Any
from .db import chunks_col
from .config import settings
import numpy as np

VECTOR_INDEX_NAME = "chunks_vector_index"


async def insert_chunks(chat_id: str, source_id: str, filename: str, source_type: str, chunk_docs: List[Dict[str, Any]]):
    """chunk_docs: [{text, embedding, metadata}]"""
    docs = []
    for c in chunk_docs:
        docs.append({
            "chat_id": chat_id,
            "source_id": source_id,
            "filename": filename,
            "source_type": source_type,
            "chunk_text": c["text"],
            "embedding": c["embedding"],
            "metadata": c.get("metadata", {}),
        })
    if docs:
        await chunks_col.insert_many(docs)
    return len(docs)


async def vector_search(chat_id: str, query_embedding: List[float], top_k: int = 6) -> List[Dict]:
    try:
        pipeline = [
            {
                "$vectorSearch": {
                    "index": VECTOR_INDEX_NAME,
                    "path": "embedding",
                    "queryVector": query_embedding,
                    "numCandidates": max(100, top_k * 20),
                    "limit": top_k,
                    "filter": {"chat_id": {"$eq": chat_id}},
                }
            },
            {
                "$project": {
                    "chunk_text": 1,
                    "filename": 1,
                    "source_id": 1,
                    "source_type": 1,
                    "metadata": 1,
                    "score": {"$meta": "vectorSearchScore"},
                }
            },
        ]
        cursor = chunks_col.aggregate(pipeline)
        results = await cursor.to_list(length=top_k)
        if results:
            return results
    except Exception:
        pass  # fall through to brute-force below (e.g. no Atlas Search index configured)

    return await _brute_force_search(chat_id, query_embedding, top_k)


async def _brute_force_search(chat_id: str, query_embedding: List[float], top_k: int) -> List[Dict]:
    cursor = chunks_col.find({"chat_id": chat_id})
    docs = await cursor.to_list(length=10000)
    if not docs:
        return []
    q = np.array(query_embedding)
    scored = []
    for d in docs:
        emb = np.array(d["embedding"])
        denom = (np.linalg.norm(q) * np.linalg.norm(emb)) or 1e-9
        score = float(np.dot(q, emb) / denom)
        scored.append((score, d))
    scored.sort(key=lambda x: x[0], reverse=True)
    out = []
    for score, d in scored[:top_k]:
        d["score"] = score
        out.append(d)
    return out


async def keyword_boost(chat_id: str, query: str, top_k: int = 6) -> List[Dict]:
    """Very lightweight keyword/BM25-ish boost: regex match on chunk_text for
    exact terms, used to complement vector search for exact-term queries."""
    terms = [t for t in query.split() if len(t) > 3][:5]
    if not terms:
        return []
    regex = "|".join(terms)
    cursor = chunks_col.find({"chat_id": chat_id, "chunk_text": {"$regex": regex, "$options": "i"}}).limit(top_k)
    return await cursor.to_list(length=top_k)


async def hybrid_search(chat_id: str, query: str, query_embedding: List[float], top_k: int = 6) -> List[Dict]:
    vec_results = await vector_search(chat_id, query_embedding, top_k)
    kw_results = await keyword_boost(chat_id, query, top_k=3)

    seen = set()
    merged = []
    for r in vec_results + kw_results:
        key = str(r.get("_id"))
        if key not in seen:
            seen.add(key)
            merged.append(r)
    return merged[:top_k + 3]


async def delete_chunks_for_source(source_id: str):
    await chunks_col.delete_many({"source_id": source_id})


async def delete_chunks_for_chat(chat_id: str):
    await chunks_col.delete_many({"chat_id": chat_id})
