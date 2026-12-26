from typing import List, Optional

from pydantic import BaseModel, Field

from .Response import LLMCandidateResponse


class Usage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: Optional[float] = None


class AnalysisResult(BaseModel):
    """What every provider returns to callers: a validated report plus how it was produced."""

    report: LLMCandidateResponse
    provider: str
    model: str
    latency_ms: int
    usage: Usage = Field(default_factory=Usage)
    warnings: List[str] = Field(default_factory=list)
    id: Optional[str] = Field(None, description="Set when the result was saved to the database")
