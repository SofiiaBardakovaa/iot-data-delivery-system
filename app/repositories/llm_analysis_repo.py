"""Persistence queries for LLM analysis records."""

from uuid import UUID
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.models.llm_analysis import LLMAnalysis


class LLMAnalysisRepository:
    @staticmethod
    def add(db: Session, item: LLMAnalysis) -> LLMAnalysis:
        db.add(item)
        db.flush()
        return item

    @staticmethod
    def get(db: Session, analysis_id: UUID) -> LLMAnalysis | None:
        return db.get(LLMAnalysis, analysis_id)

    @staticmethod
    def list(
        db: Session, *, device_id: UUID | None = None, status: str | None = None,
        limit: int = 50, offset: int = 0
    ) -> tuple[list[LLMAnalysis], int]:
        filters = []
        if device_id is not None:
            filters.append(LLMAnalysis.device_id == device_id)
        if status is not None:
            filters.append(LLMAnalysis.status == status)
        total = int(db.scalar(select(func.count(LLMAnalysis.id)).where(*filters)) or 0)
        items = list(db.scalars(
            select(LLMAnalysis).where(*filters)
            .order_by(desc(LLMAnalysis.created_at)).limit(limit).offset(offset)
        ).all())
        return items, total
