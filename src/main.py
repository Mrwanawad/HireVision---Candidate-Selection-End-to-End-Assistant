# Run from the repo root:  uvicorn main:app --app-dir src --reload
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from config.config import get_settings
from routes.base import base_router
from routes.data import data_router
from stores.LLMFactory import UnknownProviderError

app = FastAPI(
    title=get_settings().APP_NAME,
    description="HireVision: score a CV against a job with an LLM.",
    version=get_settings().APP_VERSION,
)


@app.exception_handler(UnknownProviderError)
async def unknown_provider(_: Request, exc: UnknownProviderError):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.get("/health", tags=["ops"])
async def health():
    return {"status": "ok"}


app.include_router(base_router)
app.include_router(data_router)
