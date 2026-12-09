from typing import Optional

from fastapi import APIRouter, Query

from .. import languages
from ..config import get_settings

router = APIRouter(prefix="/api", tags=["languages"])


@router.get("/languages")
def list_languages(model: Optional[str] = Query(None, max_length=40)):
    """Language capabilities for a model, derived from measured evaluation data (never hard-coded claims)."""
    m = model or get_settings().whisper_model
    st = get_settings()
    out = languages.describe(m, [x.strip() for x in st.route_models.split(",")], st.lid_model)
    out["measured_models"] = languages.available_models()
    return out
