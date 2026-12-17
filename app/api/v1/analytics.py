
"""Analytics endpoints, including LLM-based delay explanations."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.enums import UserRole
from app.core.security import require_roles
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.llm_analysis import DelayAnalysisCreate, LLMAnalysisRead
from app.services.llm_analysis_service import LLMAnalysisService


router = APIRouter(prefix="/analytics", tags=["Analytics"])

analytics_access = require_roles(
    UserRole.ADMIN,
    UserRole.OPERATOR,
)


@router.post(
    "/delay-explanations",
    response_model=LLMAnalysisRead,
    status_code=status.HTTP_200_OK,
    summary="Analyze telemetry delivery delays with an LLM",
)
def create_delay_explanation(
    payload: DelayAnalysisCreate,
    db: Session = Depends(get_db),
    user: User = Depends(analytics_access),
) -> LLMAnalysisRead:
    record = LLMAnalysisService.analyze(db, payload)
    return LLMAnalysisRead.model_validate(record)


@router.get(
    "/delay-explanations",
    response_model=PaginatedResponse[LLMAnalysisRead],
    summary="List saved LLM delay analyses",
)
def list_delay_explanations(
    device_id: UUID | None = None,
    analysis_status: str | None = Query(
        default=None,
        alias="status",
        pattern="^(pending|processing|completed|failed)$",
    ),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(analytics_access),
) -> PaginatedResponse[LLMAnalysisRead]:
    items, total = LLMAnalysisService.list(
        db,
        device_id=device_id,
        status=analysis_status,
        limit=limit,
        offset=offset,
    )

    return PaginatedResponse(
        items=[LLMAnalysisRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/delay-explanations/{analysis_id}",
    response_model=LLMAnalysisRead,
    summary="Get a saved LLM delay analysis",
)
def get_delay_explanation(
    analysis_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(analytics_access),
) -> LLMAnalysisRead:
    record = LLMAnalysisService.get(db, analysis_id)
    return LLMAnalysisRead.model_validate(record)
