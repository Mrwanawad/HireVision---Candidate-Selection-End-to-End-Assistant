from fastapi import APIRouter, Form, HTTPException, UploadFile, status
from pydantic import ValidationError

from controllers.DataController import CVFile
from models import UserEntries
from services.analyzer import UnsupportedFile, analyze_cv

data_router = APIRouter(prefix="/api/v1", tags=["api_v1"])


@data_router.post("/analyze")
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
        response = await analyze_cv(cv, entries)
    except UnsupportedFile as e:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(e)) from e
    return {"Analyzed CV": response}
