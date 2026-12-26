import asyncio

from fastapi import APIRouter, Form, HTTPException, Request, UploadFile, status
from pydantic import ValidationError

from controllers import FileRejected
from controllers.DataController import CVFile
from models import AnalysisResult, UserEntries
from services import storage
from services.analyzer import BatchItem, analyze_cv, analyze_many

data_router = APIRouter(prefix="/api/v1", tags=["api_v1"])


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@data_router.post("/analyze", response_model=AnalysisResult)
async def analyze(
    request: Request,
    file: UploadFile,
    user_entries: str = Form(..., description="JSON object matching the UserEntries schema"),
):
    try:
        entries = UserEntries.model_validate_json(user_entries)
    except ValidationError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Invalid user_entries: {e.errors()}") from e

    cv = CVFile(name=file.filename or "cv", content_type=file.content_type or "", data=await file.read())
    try:
        return await analyze_cv(cv, entries, client_key=client_ip(request))
    except FileRejected as e:
        raise HTTPException(e.status_code, str(e)) from e


@data_router.post("/analyze/batch", response_model=list[BatchItem])
async def analyze_batch(
    request: Request,
    files: list[UploadFile],
    user_entries: str = Form(..., description="JSON object matching the UserEntries schema"),
):
    """Score up to BATCH_MAX_FILES CVs against one job. Ranked best first; per-file errors are reported inline."""
    try:
        entries = UserEntries.model_validate_json(user_entries)
    except ValidationError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Invalid user_entries: {e.errors()}") from e
    cvs = [CVFile(name=f.filename or "cv", content_type=f.content_type or "", data=await f.read()) for f in files]
    try:
        return await analyze_many(cvs, entries, client_key=client_ip(request))
    except FileRejected as e:
        raise HTTPException(e.status_code, str(e)) from e


@data_router.get("/analyses")
async def list_analyses(limit: int = 50):
    if not storage.enabled():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Result storage is off (DATABASE_URL is not set).")
    return await asyncio.to_thread(storage.list_results, min(limit, 200))


@data_router.get("/analyses/{result_id}")
async def get_analysis(result_id: str):
    if not storage.enabled():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Result storage is off (DATABASE_URL is not set).")
    row = await asyncio.to_thread(storage.get_result, result_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such analysis.")
    return row
