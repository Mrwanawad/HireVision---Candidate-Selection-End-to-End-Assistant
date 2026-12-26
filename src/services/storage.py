"""Optional Postgres storage of analysis results. Off unless DATABASE_URL is set.

The CV file itself is never stored, only its SHA-256, the job criteria and the report.
The report still holds the candidate's name and quoted CV lines, so treat the table as personal data.
"""
import hashlib
import uuid
from datetime import datetime, timezone
from functools import lru_cache

from sqlalchemy import JSON, DateTime, Float, Integer, String, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column
from sqlalchemy.pool import StaticPool

from config.config import get_settings
from models import AnalysisResult, UserEntries


class Base(DeclarativeBase):
    pass


class AnalysisRecord(Base):
    __tablename__ = "analyses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    cv_sha256: Mapped[str] = mapped_column(String(64), index=True)
    job_role: Mapped[str] = mapped_column(String(200))
    entries: Mapped[dict] = mapped_column(JSON)
    provider: Mapped[str] = mapped_column(String(40))
    model: Mapped[str] = mapped_column(String(120))
    latency_ms: Mapped[int] = mapped_column(Integer)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    verdict: Mapped[str] = mapped_column(String(20))
    final_fit_score: Mapped[int] = mapped_column(Integer, index=True)
    report: Mapped[dict] = mapped_column(JSON)


@lru_cache
def get_engine(url: str):
    kwargs = {"poolclass": StaticPool, "connect_args": {"check_same_thread": False}} if url.startswith("sqlite") else {"pool_pre_ping": True, "connect_args": {"connect_timeout": 3}}
    engine = create_engine(url, **kwargs)
    Base.metadata.create_all(engine)
    return engine


def enabled() -> bool:
    s = get_settings()
    return bool(s.DATABASE_URL) and not s.DEMO_MODE


def save_result(cv_bytes: bytes, entries: UserEntries, result: AnalysisResult) -> str | None:
    if not enabled():
        return None
    record = AnalysisRecord(
        cv_sha256=hashlib.sha256(cv_bytes).hexdigest(),
        job_role=entries.job_role,
        entries=entries.model_dump(),
        provider=result.provider,
        model=result.model,
        latency_ms=result.latency_ms,
        input_tokens=result.usage.input_tokens,
        output_tokens=result.usage.output_tokens,
        cost_usd=result.usage.cost_usd,
        verdict=result.report.screening_verdict,
        final_fit_score=result.report.full_evaluation.final_fit_score,
        report=result.report.model_dump(),
    )
    with Session(get_engine(get_settings().DATABASE_URL)) as session:
        session.add(record)
        session.commit()
        return record.id


def list_results(limit: int = 50) -> list[dict]:
    with Session(get_engine(get_settings().DATABASE_URL)) as session:
        rows = session.scalars(select(AnalysisRecord).order_by(AnalysisRecord.created_at.desc()).limit(limit))
        return [
            {"id": r.id, "created_at": r.created_at, "job_role": r.job_role, "provider": r.provider,
             "model": r.model, "verdict": r.verdict, "final_fit_score": r.final_fit_score,
             "latency_ms": r.latency_ms, "cost_usd": r.cost_usd}
            for r in rows
        ]


def get_result(result_id: str) -> dict | None:
    with Session(get_engine(get_settings().DATABASE_URL)) as session:
        r = session.get(AnalysisRecord, result_id)
        if r is None:
            return None
        return {"id": r.id, "created_at": r.created_at, "entries": r.entries, "provider": r.provider,
                "model": r.model, "latency_ms": r.latency_ms, "cost_usd": r.cost_usd, "report": r.report}
