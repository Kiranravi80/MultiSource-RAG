"""
MongoDB connection + collection handles + GridFS bucket.
Single database for everything: chats, messages, sources, chunks, raw files (GridFS).
No user/auth collections exist.
"""
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorGridFSBucket
from .config import settings

client = AsyncIOMotorClient(settings.mongodb_uri)
db = client[settings.mongodb_db_name]

chats_col = db["chats"]
messages_col = db["messages"]
sources_col = db["sources"]
chunks_col = db["chunks"]
sql_query_log_col = db["sql_query_log"]

fs_bucket = AsyncIOMotorGridFSBucket(db, bucket_name="raw_files")


async def ensure_indexes():
    """Create standard (non-vector) indexes. Vector Search index on `chunks.embedding`
    must be created once via Atlas UI/API (see scripts/create_vector_index.py)."""
    await chats_col.create_index("chat_id", unique=True)
    await messages_col.create_index([("chat_id", 1), ("timestamp", 1)])
    await sources_col.create_index([("chat_id", 1)])
    await chunks_col.create_index([("chat_id", 1)])
    await sql_query_log_col.create_index([("chat_id", 1)])
