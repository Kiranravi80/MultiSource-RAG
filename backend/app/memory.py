"""
Conversation memory: stores full history in Mongo (`messages` collection) for
persistence across reloads, but only feeds a rolling window (last N raw
turns) + a running summary of older turns into each LLM call so long chats
don't blow the context window.
"""
from typing import List, Dict
from .db import messages_col, chats_col
from .groq_client import chat_completion
from datetime import datetime

LAST_N_TURNS = 8  # raw turns (user+assistant pairs count as 2 messages each)
SUMMARIZE_THRESHOLD = 20  # once history exceeds this many messages, summarize the older portion


async def add_message(chat_id: str, role: str, content: str, cited_sources: List[Dict] = None):
    doc = {
        "chat_id": chat_id,
        "role": role,
        "content": content,
        "timestamp": datetime.utcnow(),
        "cited_sources": cited_sources or [],
    }
    await messages_col.insert_one(doc)
    await chats_col.update_one({"chat_id": chat_id}, {"$set": {"updated_at": datetime.utcnow()}})
    return doc


async def get_full_history(chat_id: str) -> List[Dict]:
    cursor = messages_col.find({"chat_id": chat_id}).sort("timestamp", 1)
    return await cursor.to_list(length=10000)


async def get_context_messages(chat_id: str) -> List[Dict]:
    """Returns [{role, content}] ready to feed into Groq: an optional summary
    system message covering older turns, plus the last N raw turns verbatim."""
    history = await get_full_history(chat_id)
    if len(history) <= LAST_N_TURNS:
        return [{"role": h["role"], "content": h["content"]} for h in history if h["role"] in ("user", "assistant")]

    older = history[: len(history) - LAST_N_TURNS]
    recent = history[len(history) - LAST_N_TURNS :]

    summary = await _get_or_build_summary(chat_id, older)
    messages = []
    if summary:
        messages.append({"role": "system", "content": f"Summary of earlier conversation in this chat:\n{summary}"})
    messages.extend({"role": h["role"], "content": h["content"]} for h in recent if h["role"] in ("user", "assistant"))
    return messages


async def _get_or_build_summary(chat_id: str, older_messages: List[Dict]) -> str:
    chat_doc = await chats_col.find_one({"chat_id": chat_id})
    cached = (chat_doc or {}).get("memory_summary")
    cached_upto = (chat_doc or {}).get("memory_summary_upto", 0)

    if cached and cached_upto >= len(older_messages):
        return cached

    transcript = "\n".join(f"{m['role']}: {m['content']}" for m in older_messages)
    prompt = [
        {"role": "system", "content": "Summarize this conversation concisely, preserving key facts, decisions, and any specific figures/names mentioned. This summary will be used as context memory for continuing the conversation."},
        {"role": "user", "content": transcript[:12000]},
    ]
    try:
        summary = chat_completion(prompt, temperature=0.1)
    except Exception:
        summary = cached or ""

    await chats_col.update_one(
        {"chat_id": chat_id},
        {"$set": {"memory_summary": summary, "memory_summary_upto": len(older_messages)}},
    )
    return summary
