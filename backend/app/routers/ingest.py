"""
/ingest endpoints: file upload (multipart, attached inline in the chat
message box) and DB-connection ingestion (from the "Add DB source" modal).
"""
from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from typing import List

from ..models import DBConnectRequest
from ..ingestion.pipeline import ingest_file, ingest_db_source
from ..config import settings

router = APIRouter(prefix="/ingest", tags=["ingest"])


@router.post("/file")
async def ingest_file_endpoint(chat_id: str = Form(...), file: UploadFile = File(...)):
    content = await file.read()
    size_mb = len(content) / (1024 * 1024)
    if size_mb > settings.max_upload_mb:
        raise HTTPException(400, f"'{file.filename}' is {size_mb:.1f}MB, exceeding the {settings.max_upload_mb}MB limit.")
    result = await ingest_file(chat_id, file.filename, content, file.content_type)
    return result


@router.post("/files")
async def ingest_files_endpoint(chat_id: str = Form(...), files: List[UploadFile] = File(...)):
    results = []
    for file in files:
        content = await file.read()
        size_mb = len(content) / (1024 * 1024)
        if size_mb > settings.max_upload_mb:
            results.append({"ok": False, "filename": file.filename, "error": f"exceeds {settings.max_upload_mb}MB limit"})
            continue
        result = await ingest_file(chat_id, file.filename, content, file.content_type)
        results.append(result)
    return {"results": results}


@router.post("/db")
async def ingest_db_endpoint(body: DBConnectRequest):
    if not body.connection_string:
        raise HTTPException(400, "connection_string is required")
    result = await ingest_db_source(body.chat_id, body.dialect, body.connection_string, body.label)
    return result
