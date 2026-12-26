from fastapi import APIRouter

from config.config import get_settings

base_router = APIRouter(prefix="/api/v1", tags=["api_v1"])


@base_router.get("/")
async def read_root():
    s = get_settings()
    return {
        "APP Name": s.APP_NAME,
        "APP Version": s.APP_VERSION,
        "Currently Serving LLM": s.LLM_PROVIDER,
    }
