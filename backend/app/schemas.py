from datetime import datetime
from typing import List
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_CONTENT = 500_000


class TranscriptionCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    content: str = Field(max_length=MAX_CONTENT)
    language: str | None = Field(default=None, max_length=64)
    duration_seconds: float = Field(default=0, ge=0, le=86_400)

    @field_validator("title")
    @classmethod
    def _strip_title(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("title must not be blank")
        return v


class TranscriptionUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)

@field_validator("title")
@classmethod
def _strip_update_title(cls, v: str | None) -> str | None:
    if v is None:
        return v
    v = v.strip()
    if not v:
        raise ValueError("title must not be blank")
    return v
class TranscriptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    content: str
    language: str | None
    duration_seconds: float
    word_count: int
    created_at: datetime
    updated_at: datetime


class TranscriptionPage(BaseModel):
    items: List[TranscriptionOut]
    total: int
    page: int
    page_size: int


class LanguageCount(BaseModel):
    language: str
    count: int


class DashboardStats(BaseModel):
    by_language: List[LanguageCount] = []
    total_transcriptions: int
    total_sessions: int
    total_words: int
    total_duration_seconds: float
    recent: List[TranscriptionOut]


class HealthOut(BaseModel):
    status: str
    database: str
    model: str
    model_loaded: bool
    device: str | None = None
