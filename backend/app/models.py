"""
Pydantic request/response models. No user/auth models — chat_id is a
locally-generated UUID used purely as a storage-scoping key.
"""
from pydantic import BaseModel, Field
from typing import Optional, List, Any, Literal
from datetime import datetime
import uuid


def new_id() -> str:
    return str(uuid.uuid4())


class ChatCreate(BaseModel):
    title: Optional[str] = "New chat"


class ChatRename(BaseModel):
    title: str


class ChatOut(BaseModel):
    chat_id: str
    title: str
    created_at: datetime
    updated_at: datetime


class SourceOut(BaseModel):
    source_id: str
    chat_id: str
    filename: str
    type: str
    status: Literal["processing", "ready", "error"]
    chunk_count: int = 0
    error_message: Optional[str] = None
    created_at: datetime
    file_ref: Optional[str] = None  # gridfs id or object-store key
    extra: dict = {}


class DBConnectRequest(BaseModel):
    chat_id: str
    dialect: Literal["postgres", "mysql", "sqlite"]
    connection_string: Optional[str] = None
    # For sqlite, a path/uploaded file is used instead of connection string
    label: Optional[str] = None


class ChatMessageIn(BaseModel):
    chat_id: str
    message: str


class CitedSource(BaseModel):
    source_id: str
    filename: str
    location: Optional[str] = None  # e.g. "page 3", "sheet Sales row 12", "00:03:21"


class MessageOut(BaseModel):
    message_id: str
    chat_id: str
    role: Literal["user", "assistant", "system"]
    content: str
    timestamp: datetime
    cited_sources: List[CitedSource] = []
