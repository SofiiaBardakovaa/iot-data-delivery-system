"""API contracts for LLM-based delivery delay explanations."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class DelayAnalysisCreate(BaseModel):
    device_id: UUID
    period_from: datetime
    period_to: datetime

    @model_validator(mode="after")
    def validate_period(self):
        if self.period_from.tzinfo is None or self.period_to.tzinfo is None:
            raise ValueError("Both period boundaries must include timezone information.")
        if self.period_from >= self.period_to:
            raise ValueError("period_from must be earlier than period_to.")
        return self


class PossibleCause(BaseModel):
    cause: str = Field(min_length=2, max_length=300)
    explanation: str = Field(min_length=2, max_length=3000)
    supporting_evidence: list[str] = Field(default_factory=list, max_length=12)
    confidence: Literal["low", "medium", "high"] = "low"


class DelayExplanation(BaseModel):
    summary: str = Field(min_length=2, max_length=3000)
    possible_causes: list[PossibleCause] = Field(default_factory=list, max_length=10)
    recommendations: list[str] = Field(default_factory=list, max_length=10)
    limitations: list[str] = Field(default_factory=list, max_length=10)


class LLMAnalysisRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    device_id: UUID
    period_start: datetime
    period_end: datetime
    status: Literal["pending", "processing", "completed", "failed"]
    input_summary: dict[str, Any]
    result: DelayExplanation | None
    model_name: str | None
    error_message: str | None
    created_at: datetime
    completed_at: datetime | None
