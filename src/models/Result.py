from typing import List, Optional

from pydantic import BaseModel, Field

from .Response import LLMCandidateResponse


class Usage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: Optional[float] = None


class EvidenceQuote(BaseModel):
    text: str
    supports: str = Field(..., description="What the quote backs: final_fit_score or a skill")
    verified: Optional[bool] = Field(None, description="Found in the CV text; None when the CV was an image")


class AnalysisResult(BaseModel):
    """What every provider returns to callers: a validated report plus how it was produced."""

    report: LLMCandidateResponse
    provider: str
    model: str
    latency_ms: int
    usage: Usage = Field(default_factory=Usage)
    warnings: List[str] = Field(default_factory=list)
    evidence: List[EvidenceQuote] = Field(default_factory=list)
    evidence_verified_ratio: Optional[float] = Field(None, description="Share of quotes found in the CV")
    injection_flags: List[str] = Field(
        default_factory=list, description="CV text aimed at the evaluator, or hidden from human readers"
    )
    id: Optional[str] = Field(None, description="Set when the result was saved to the database")
