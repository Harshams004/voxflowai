"""Application settings, loaded from environment variables / .env (no secrets in code)."""
from functools import lru_cache
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    database_url: str = "postgresql+psycopg://voxflow:voxflow@localhost:5432/voxflow"
    cors_origins: str = "http://localhost:5173"
    log_level: str = "INFO"

    # Faster-Whisper
    whisper_model: str = "small"
    whisper_device: str = "auto"          # auto | cuda | cpu
    whisper_compute_type: str = "auto"    # auto | float16 | int8 ...
    whisper_model_dir: str | None = None
    whisper_beam_size: int = 1
    preload_model: bool = False
    codeswitch_refine: bool = True                   # keep English words in Latin script inside native speech
    route_models: str = "small,large-v3"            # models the auto-router may choose between
    lid_model: str = "large-v3"                         # model used for language identification in auto mode
    whisper_max_new_tokens: int = 440                # byte-level BPE: Indic scripts need up to ~3 tokens per character
    heavy_script_buffer_seconds: float = 9.0         # force-finalize earlier for token-hungry scripts (Kannada, Telugu, ...)
    max_loaded_models: int = 2                       # LRU cache of loaded Whisper models (VRAM!)
    language_model_routes: str = "{}"                # JSON, e.g. {"kn":"large-v3","te":"large-v3"}

    # Streaming / limits
    max_audio_chunk_bytes: int = 256 * 1024         # per WebSocket frame
    max_session_seconds: int = 60 * 30              # hard cap per session
    max_buffer_seconds: float = 15.0                # force-finalize beyond this
    partial_interval_seconds: float = 1.0           # min audio between decodes
    silence_finalize_seconds: float = 0.8           # trailing silence => finalize
    silence_rms_threshold: float = 0.008

    # Future auth hook (not enforced in MVP)
    auth_enabled: bool = False
    api_token: str | None = None

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @field_validator("log_level")
    @classmethod
    def _upper(cls, v: str) -> str:
        return v.upper()


@lru_cache
def get_settings() -> Settings:
    return Settings()
