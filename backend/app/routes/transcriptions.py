from datetime import date
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from .. import crud, schemas
from ..database import get_db

router = APIRouter(prefix="/api/transcriptions", tags=["transcriptions"])


def _list(db, q, date_from, date_to, sort, page, page_size, language=None) -> schemas.TranscriptionPage:
    items, total = crud.list_transcriptions(
        db, q=q, language=language, date_from=date_from, date_to=date_to, sort=sort, page=page, page_size=page_size
    )
    return schemas.TranscriptionPage(items=items, total=total, page=page, page_size=page_size)


@router.get("", response_model=schemas.TranscriptionPage)
def list_transcriptions(
    q: Optional[str] = Query(None, max_length=200),
    language: Optional[str] = Query(None, max_length=16),
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    sort: Literal["newest", "oldest"] = "newest",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    return _list(db, q, date_from, date_to, sort, page, page_size, language)


# Declared before /{id} so "search" is not parsed as a UUID.

@router.get("/search", response_model=schemas.TranscriptionPage)
def search_transcriptions(
    q: str = Query(..., min_length=1, max_length=200),
    language: Optional[str] = Query(None, max_length=16),
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    sort: Literal["newest", "oldest"] = "newest",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    return _list(db, q, date_from, date_to, sort, page, page_size, language)



@router.post("", response_model=schemas.TranscriptionOut, status_code=201)
def create_transcription(body: schemas.TranscriptionCreate, db: Session = Depends(get_db)):
    return crud.create_transcription(db, body)


@router.get("/{tid}", response_model=schemas.TranscriptionOut)
def get_transcription(tid: UUID, db: Session = Depends(get_db)):
    obj = crud.get_transcription(db, tid)
    if not obj:
        raise HTTPException(404, "Transcription not found")
    return obj


@router.put("/{tid}", response_model=schemas.TranscriptionOut)
def update_transcription(tid: UUID, body: schemas.TranscriptionUpdate, db: Session = Depends(get_db)):
    obj = crud.get_transcription(db, tid)
    if not obj:
        raise HTTPException(404, "Transcription not found")
    return crud.update_transcription(db, obj, body)


@router.delete("/{tid}", status_code=204)
def delete_transcription(tid: UUID, db: Session = Depends(get_db)):
    obj = crud.get_transcription(db, tid)
    if not obj:
        raise HTTPException(404, "Transcription not found")
    crud.delete_transcription(db, obj)
    return Response(status_code=204)
