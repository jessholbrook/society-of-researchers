"""Document upload routes for evidence gathering."""

from __future__ import annotations

import asyncio
import uuid

from fastapi import APIRouter, HTTPException, UploadFile

from ..engine.documents import (
    MAX_PROJECT_CHARS,
    MAX_UPLOAD_BYTES,
    DocumentError,
    extract_text,
)

router = APIRouter(prefix="/api/projects/{project_id}/documents", tags=["documents"])


def _get_db():
    from ..main import app_state
    return app_state["db"]


@router.post("")
async def upload_document(project_id: str, file: UploadFile):
    """Upload a document and keep its text."""
    db = _get_db()
    if not await db.get_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found")
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")
    if (file.size or 0) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413, detail=f"Files can be up to {MAX_UPLOAD_BYTES // 1024 // 1024} MB."
        )

    raw = await file.read()
    try:
        # Off the event loop: a long PDF would otherwise stall every live run.
        text = await asyncio.to_thread(extract_text, file.filename, raw)
    except DocumentError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    used = sum(d["text_length"] for d in await db.list_documents(project_id))
    if used + len(text) > MAX_PROJECT_CHARS:
        raise HTTPException(
            status_code=413,
            detail=(
                f"Too much text. This file has {len(text):,} characters and the project has "
                f"room for {max(0, MAX_PROJECT_CHARS - used):,} more, because every agent "
                "reads every document in full. Upload an excerpt, or remove another document."
            ),
        )

    return await db.create_document(
        doc_id=uuid.uuid4().hex[:8],
        project_id=project_id,
        filename=file.filename,
        content_type=file.content_type or "application/octet-stream",
        extracted_text=text,
    )


@router.get("")
async def list_documents(project_id: str):
    """List all uploaded documents for a project."""
    return await _get_db().list_documents(project_id)


@router.delete("/{doc_id}")
async def delete_document(project_id: str, doc_id: str):
    """Delete an uploaded document."""
    await _get_db().delete_document(project_id, doc_id)
    return {"ok": True}
