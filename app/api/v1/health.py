from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db

router = APIRouter(prefix="/health", tags=["health"])
public_router = APIRouter(prefix="/public", tags=["public information"])


@public_router.get("/support-contact")
def support_contact():
    settings = get_settings()
    return {
        "owner_role": "manager",
        "owner_email": settings.support_owner_email,
        "coverage_timezone": settings.support_coverage_timezone,
        "coverage_start": settings.support_coverage_start,
        "coverage_end": settings.support_coverage_end,
        "escalation_role": "platform_administrator",
        "escalation_email": settings.support_escalation_email,
        "escalation_policy": (
            "urgent_incidents_immediate; "
            "standard_unresolved_after_one_coverage_hour"
        ),
    }


@router.get("/live")
def live():
    return {"status": "live"}


@router.get("/ready")
def ready(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(status_code=503, detail="database_unavailable") from None
    return {"status": "ready"}
