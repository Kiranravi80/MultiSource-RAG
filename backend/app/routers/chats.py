"""
CRUD for chat threads. No auth — chat_id is just a locally-generated UUID
used as a storage-scoping key, stored client-side (e.g. localStorage sidebar
list) and server-side in the `chats` collection.
"""
from fastapi import APIRouter, HTTPException
from datetime import datetime
from typing import List

from ..models import ChatCreate, ChatRename, ChatOut, new_id
from ..db import chats_col, messages_col, sources_col
from ..vector_store import delete_chunks_for_chat

router = APIRouter(prefix="/chats", tags=["chats"])


@router.post("", response_model=ChatOut)
async def create_chat(body: ChatCreate):
    chat_id = new_id()
    now = datetime.utcnow()
    doc = {"chat_id": chat_id, "title": body.title or "New chat", "created_at": now, "updated_at": now}
    await chats_col.insert_one(doc)
    return ChatOut(**doc)


@router.get("", response_model=List[ChatOut])
async def list_chats():
    cursor = chats_col.find({}).sort("updated_at", -1)
    docs = await cursor.to_list(length=1000)
    return [ChatOut(**d) for d in docs]


@router.get("/{chat_id}", response_model=ChatOut)
async def get_chat(chat_id: str):
    doc = await chats_col.find_one({"chat_id": chat_id})
    if not doc:
        raise HTTPException(404, "Chat not found")
    return ChatOut(**doc)


@router.patch("/{chat_id}", response_model=ChatOut)
async def rename_chat(chat_id: str, body: ChatRename):
    result = await chats_col.find_one_and_update(
        {"chat_id": chat_id},
        {"$set": {"title": body.title, "updated_at": datetime.utcnow()}},
        return_document=True,
    )
    if not result:
        raise HTTPException(404, "Chat not found")
    return ChatOut(**result)


@router.delete("/{chat_id}")
async def delete_chat(chat_id: str):
    await chats_col.delete_one({"chat_id": chat_id})
    await messages_col.delete_many({"chat_id": chat_id})
    await sources_col.delete_many({"chat_id": chat_id})
    await delete_chunks_for_chat(chat_id)
    return {"ok": True}


@router.get("/{chat_id}/messages")
async def get_messages(chat_id: str):
    from ..memory import get_full_history
    history = await get_full_history(chat_id)
    for h in history:
        h["_id"] = str(h["_id"])
    return history


@router.get("/{chat_id}/sources")
async def get_sources(chat_id: str):
    cursor = sources_col.find({"chat_id": chat_id})
    docs = await cursor.to_list(length=1000)
    for d in docs:
        d["_id"] = str(d["_id"])
        d.pop("extra", None)  # avoid leaking connection strings/schema bulk to frontend list view
    return docs


@router.delete("/{chat_id}/sources/{source_id}")
async def delete_source(chat_id: str, source_id: str):
    from ..vector_store import delete_chunks_for_source
    await sources_col.delete_one({"chat_id": chat_id, "source_id": source_id})
    await delete_chunks_for_source(source_id)
    return {"ok": True}
