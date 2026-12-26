from fastapi import APIRouter, Form, HTTPException, UploadFile, status
from pydantic import ValidationError

from controllers.DataController import CVFile
from models import AnalysisResult, UserEntries
from controllers import FileRejected
from services.analyzer import analyze_cv

data_router = APIRouter(prefix="/api/v1", tags=["api_v1"])


@data_router.post("/analyze", response_model=AnalysisResult)
async def analyze(
    file: UploadFile,
    user_entries: str = Form(..., description="JSON object matching the UserEntries schema"),
):
    try:
        entries = UserEntries.model_validate_json(user_entries)
    except ValidationError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Invalid user_entries: {e.errors()}") from e

    cv = CVFile(name=file.filename or "cv", content_type=file.content_type or "", data=await file.read())
    try:
        return await analyze_cv(cv, entries)
    except FileRejected as e:
        raise HTTPException(e.status_code, str(e)) from e
