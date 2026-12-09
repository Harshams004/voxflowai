import math
import re
from datetime import date, datetime, time, timedelta, timezone
from typing import Optional
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from . import models, schemas


def count_words(text: str) -> int:
    return len(text.split())


def _escape_like(s: str) -> str:
    return re.sub(r"([\\%_])", r"\\\1", s)


def list_transcriptions(
    db: Session,
    *,
    q: Optional[str] = None,
    language: Optional[str] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    sort: str = "newest",
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[models.Transcription], int]:
    stmt = select(models.Transcription)
    if q and q.strip():
        pat = f"%{_escape_like(q.strip())}%"
        stmt = stmt.where(
            or_(
                models.Transcription.title.ilike(pat, escape="\\"),
                models.Transcription.content.ilike(pat, escape="\\"),
            )
        )
    if language:
        stmt = stmt.where(models.Transcription.language.ilike(f"%{_escape_like(language.strip())}%", escape="\\"))
    if date_from:
        stmt = stmt.where(
            models.Transcription.created_at >= datetime.combine(date_from, time.min, tzinfo=timezone.utc)
        )
    if date_to:
        stmt = stmt.where(
            models.Transcription.created_at
            < datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=timezone.utc)
        )
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    order = (
        models.Transcription.created_at.asc()
        if sort == "oldest"
        else models.Transcription.created_at.desc()
    )
    items = db.scalars(stmt.order_by(order).offset((page - 1) * page_size).limit(page_size)).all()
    return list(items), total


def get_transcription(db: Session, tid: UUID) -> Optional[models.Transcription]:
    return db.get(models.Transcription, tid)


def create_transcription(db: Session, data: schemas.TranscriptionCreate) -> models.Transcription:
    obj = models.Transcription(
        title=data.title,
        content=data.content,
        language=data.language,
        duration_seconds=data.duration_seconds,
        word_count=count_words(data.content),
    )
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


def update_transcription(
    db: Session, obj: models.Transcription, data: schemas.TranscriptionUpdate
) -> models.Transcription:
    changes = data.model_dump(exclude_unset=True)
    for k, v in changes.items():
        if k == "title" and v is not None:
            v = v.strip()
        setattr(obj, k, v)
    if "content" in changes and changes["content"] is not None:
        obj.word_count = count_words(obj.content)
    obj.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(obj)
    return obj


def delete_transcription(db: Session, obj: models.Transcription) -> None:
    db.delete(obj)
    db.commit()


def dashboard_stats(db: Session, recent_n: int = 5) -> dict:
    total, words, dur = db.execute(
        select(
            func.count(models.Transcription.id),
            func.coalesce(func.sum(models.Transcription.word_count), 0),
            func.coalesce(func.sum(models.Transcription.duration_seconds), 0.0),
        )
    ).one()
    recent = db.scalars(
        select(models.Transcription).order_by(models.Transcription.created_at.desc()).limit(recent_n)
    ).all()
    # A "recording session" == a saved recording with non-zero duration.
    sessions = db.scalar(
        select(func.count(models.Transcription.id)).where(models.Transcription.duration_seconds > 0)
    ) or 0
    by_lang: dict = {}
    for (lang,) in db.execute(select(models.Transcription.language)).all():
        for code in (lang or "unknown").split("+"):
            by_lang[code] = by_lang.get(code, 0) + 1
    return {
        "by_language": [{"language": k, "count": v} for k, v in sorted(by_lang.items(), key=lambda kv: -kv[1])],
        "total_transcriptions": int(total),
        "total_sessions": int(sessions),
        "total_words": int(words),
        "total_duration_seconds": float(dur),
        "recent": list(recent),
    }
