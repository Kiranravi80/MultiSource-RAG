"""
Orchestrates ingestion for any uploaded file: detects type by extension,
dispatches to the right parser, chunks, embeds, stores raw file + chunks +
source metadata. Also handles the sqlite-file-as-upload case (treated as a
DB source rather than a generic binary blob).
"""
from typing import Dict, Any
import os
import pandas as pd

from ..models import new_id
from ..db import sources_col
from ..storage.router import store_raw_file
from ..embeddings import embed_texts
from ..vector_store import insert_chunks
from ..chunking import recursive_chunk_text
from . import documents, spreadsheets, images, audio_video, databases
from datetime import datetime

DOC_EXT = {".pdf": "pdf", ".docx": "docx", ".pptx": "pptx"}
SHEET_EXT = {".csv": "csv", ".xlsx": "xlsx", ".xls": "xlsx"}
IMAGE_EXT = {".jpg": "image", ".jpeg": "image", ".png": "image", ".gif": "image", ".bmp": "image", ".webp": "image"}
AUDIO_EXT = {".mp3": "audio", ".wav": "audio", ".m4a": "audio", ".ogg": "audio"}
VIDEO_EXT = {".mp4": "video", ".mov": "video", ".webm": "video"}
DB_EXT = {".db": "sqlite_file", ".sqlite": "sqlite_file", ".sqlite3": "sqlite_file"}


def detect_type(filename: str) -> str:
    ext = os.path.splitext(filename.lower())[1]
    if ext in DOC_EXT:
        return DOC_EXT[ext]
    if ext in SHEET_EXT:
        return SHEET_EXT[ext]
    if ext in IMAGE_EXT:
        return "image"
    if ext in AUDIO_EXT:
        return "audio"
    if ext in VIDEO_EXT:
        return "video"
    if ext in DB_EXT:
        return "sqlite_file"
    return "unknown"


async def _create_source_doc(chat_id: str, filename: str, source_type: str) -> str:
    source_id = new_id()
    await sources_col.insert_one({
        "source_id": source_id,
        "chat_id": chat_id,
        "filename": filename,
        "type": source_type,
        "status": "processing",
        "chunk_count": 0,
        "error_message": None,
        "created_at": datetime.utcnow(),
        "file_ref": None,
        "extra": {},
    })
    return source_id


async def _finalize_source(source_id: str, chunk_count: int, file_ref: str = None, extra: Dict = None, error: str = None):
    update = {"chunk_count": chunk_count}
    if file_ref:
        update["file_ref"] = file_ref
    if extra:
        update["extra"] = extra
    if error:
        update["status"] = "error"
        update["error_message"] = error
    else:
        update["status"] = "ready"
    await sources_col.update_one({"source_id": source_id}, {"$set": update})


async def ingest_file(chat_id: str, filename: str, content: bytes, content_type: str = None) -> Dict[str, Any]:
    source_type = detect_type(filename)
    if source_type == "unknown":
        return {"ok": False, "error": f"Unsupported file type: {filename}. Supported: PDF, DOCX, PPTX, XLSX, CSV, images, audio, video, sqlite (.db)."}

    source_id = await _create_source_doc(chat_id, filename, source_type)

    try:
        file_ref = await store_raw_file(filename, content, content_type, source_type)

        chunk_dicts = []
        extra = {}

        if source_type in ("pdf", "docx", "pptx"):
            if source_type == "pdf":
                blocks = documents.parse_pdf(content)
            elif source_type == "docx":
                blocks = documents.parse_docx(content)
            else:
                blocks = documents.parse_pptx(content)

            if not blocks:
                raise ValueError("No extractable text found in document (it may be scanned/image-only).")

            for block in blocks:
                sub_chunks = recursive_chunk_text(block["text"])
                for sc in sub_chunks:
                    chunk_dicts.append({"text": sc, "metadata": block["metadata"]})

        elif source_type == "csv" or source_type == "xlsx":
            if os.path.splitext(filename.lower())[1] == ".csv":
                sheets = spreadsheets.parse_csv(content)
            else:
                sheets = spreadsheets.parse_xlsx(content)
            chunk_dicts = spreadsheets.dataframe_to_chunk_dicts(sheets)
            # persist a small on-disk cache of the dataframe(s) for text-to-pandas aggregate queries
            cache_dir = os.path.join(".data", "sheets", source_id)
            os.makedirs(cache_dir, exist_ok=True)
            for name, df in sheets.items():
                safe_name = "".join(c if c.isalnum() else "_" for c in name)
                df.to_pickle(os.path.join(cache_dir, f"{safe_name}.pkl"))
            extra["sheet_names"] = list(sheets.keys())
            extra["cache_dir"] = cache_dir

        elif source_type == "image":
            result = images.describe_image_with_fallback(content, filename)
            sub_chunks = recursive_chunk_text(result["text"]) or [result["text"]]
            for sc in sub_chunks:
                chunk_dicts.append({"text": sc, "metadata": result["metadata"]})

        elif source_type == "audio":
            chunk_dicts = audio_video.transcribe_audio_file(content, filename)

        elif source_type == "video":
            audio_bytes = audio_video.extract_audio_from_video(content, filename)
            chunk_dicts = audio_video.transcribe_audio_file(audio_bytes, filename)
            try:
                frame_chunks = audio_video.sample_video_frames_descriptions(content, filename)
                chunk_dicts.extend(frame_chunks)
            except Exception:
                pass

        elif source_type == "sqlite_file":
            # treat as a DB source: save file, introspect schema, no text chunks needed
            # (handled via ingest_db_source instead) -- store raw + minimal note chunk
            local_path = os.path.join(".data", "sqlite_uploads", f"{source_id}.db")
            os.makedirs(os.path.dirname(local_path), exist_ok=True)
            with open(local_path, "wb") as f:
                f.write(content)
            conn_str = f"sqlite:///{os.path.abspath(local_path)}"
            schema_info = databases.introspect_schema(conn_str)
            from ..chunking import chunk_db_schema
            chunk_dicts = chunk_db_schema(schema_info)
            extra = {"connection_string": conn_str, "dialect": "sqlite", "schema": schema_info}

        if not chunk_dicts:
            raise ValueError("No content could be extracted/chunked from this file.")

        texts = [c["text"] for c in chunk_dicts]
        embeddings = embed_texts(texts)
        for c, e in zip(chunk_dicts, embeddings):
            c["embedding"] = e

        count = await insert_chunks(chat_id, source_id, filename, source_type, chunk_dicts)
        await _finalize_source(source_id, count, file_ref=file_ref, extra=extra)

        return {"ok": True, "source_id": source_id, "filename": filename, "type": source_type, "chunk_count": count}

    except Exception as e:
        await _finalize_source(source_id, 0, error=str(e))
        return {"ok": False, "source_id": source_id, "filename": filename, "error": str(e)}


async def ingest_db_source(chat_id: str, dialect: str, connection_string: str, label: str = None) -> Dict[str, Any]:
    filename = label or f"{dialect}-database"
    source_id = await _create_source_doc(chat_id, filename, f"{dialect}_db")
    try:
        schema_info = databases.introspect_schema(connection_string)
        if not schema_info:
            raise ValueError("No tables found / could not introspect schema. Check the connection string and permissions.")

        from ..chunking import chunk_db_schema
        chunk_dicts = chunk_db_schema(schema_info)
        texts = [c["text"] for c in chunk_dicts]
        embeddings = embed_texts(texts)
        for c, e in zip(chunk_dicts, embeddings):
            c["embedding"] = e

        count = await insert_chunks(chat_id, source_id, filename, f"{dialect}_db", chunk_dicts)
        extra = {"connection_string": connection_string, "dialect": dialect, "schema": schema_info, "table_count": len(schema_info)}
        await _finalize_source(source_id, count, file_ref=None, extra=extra)
        return {"ok": True, "source_id": source_id, "filename": filename, "type": f"{dialect}_db", "chunk_count": count, "table_count": len(schema_info)}
    except Exception as e:
        await _finalize_source(source_id, 0, error=str(e))
        return {"ok": False, "source_id": source_id, "filename": filename, "error": str(e)}
