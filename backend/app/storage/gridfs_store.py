"""
Raw-file storage on MongoDB GridFS (default, used for docs/images/small files).
"""
from ..db import fs_bucket
from bson import ObjectId


async def save_file(filename: str, content: bytes, content_type: str = None) -> str:
    metadata = {"content_type": content_type} if content_type else {}
    file_id = await fs_bucket.upload_from_stream(filename, content, metadata=metadata)
    return str(file_id)


async def read_file(file_id: str) -> bytes:
    stream = await fs_bucket.open_download_stream(ObjectId(file_id))
    return await stream.read()


async def delete_file(file_id: str):
    try:
        await fs_bucket.delete(ObjectId(file_id))
    except Exception:
        pass
