from fastapi import APIRouter, Form, HTTPException, Request, UploadFile, status
from pydantic import ValidationError

from controllers import FileRejected
from controllers.DataController import CVFile
from models import AnalysisResult, UserEntries
from services.analyzer import analyze_cv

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
