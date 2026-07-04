"""
Decides where a raw file's bytes should live: GridFS by default, or the
configured object store if the file is large (audio/video mainly) and
exceeds the configurable threshold.

Returns a `file_ref` string stored on the `sources` document, prefixed so
the retrieval side knows how to fetch it back:
  gridfs:<id>
  objectstore://<bucket>/<key>
"""
from ..config import settings
from . import gridfs_store, object_store
import uuid


async def store_raw_file(filename: str, content: bytes, content_type: str = None, source_type: str = "") -> str:
    size_mb = len(content) / (1024 * 1024)
    is_media = source_type in ("audio", "video")

    if is_media and size_mb > settings.large_file_threshold_mb and object_store.is_configured():
        key = f"{uuid.uuid4()}_{filename}"
        return object_store.save_bytes(key, content, content_type)

    if is_media and size_mb > settings.large_file_threshold_mb and not object_store.is_configured():
        # Still allow it, but warn via exception caught by caller -> surfaced as inline chat error
        raise RuntimeError(
            f"'{filename}' is {size_mb:.1f}MB, above the {settings.large_file_threshold_mb}MB "
            "threshold for MongoDB storage, and no object storage (R2/B2) is configured. "
            "Configure OBJECT_STORE_PROVIDER in .env or use a smaller file."
        )

    file_id = await gridfs_store.save_file(filename, content, content_type)
    return f"gridfs:{file_id}"


async def read_raw_file(file_ref: str) -> bytes:
    if file_ref.startswith("gridfs:"):
        return await gridfs_store.read_file(file_ref.split(":", 1)[1])
    elif file_ref.startswith("objectstore://"):
        _, rest = file_ref.split("://", 1)
        bucket, key = rest.split("/", 1)
        return object_store.read_bytes(key)
    raise ValueError(f"Unknown file_ref scheme: {file_ref}")
