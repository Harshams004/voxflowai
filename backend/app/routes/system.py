from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import crud, schemas
from ..config import get_settings
from ..database import get_db
from ..transcription_service import get_transcriber

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health", response_model=schemas.HealthOut)
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        db_state = "ok"
    except Exception:
        db_state = "unavailable"
    t = get_transcriber()
    return schemas.HealthOut(
        status="ok" if db_state == "ok" else "degraded",
        database=db_state,
        model=get_settings().whisper_model,
        model_loaded=t.loaded,
        device=t.device,
    )


@router.get("/dashboard/stats", response_model=schemas.DashboardStats)
def stats(db: Session = Depends(get_db)):
    return crud.dashboard_stats(db)
