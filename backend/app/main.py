import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, WebSocket
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from .config import get_settings
from .routes import languages, system, transcriptions
from .transcription_service import get_transcriber
from .websocket import transcribe_endpoint

settings = get_settings()
logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("voxflow")


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.preload_model:
        import asyncio

        try:
            await asyncio.to_thread(get_transcriber().load)
        except Exception:  # noqa: BLE001
            log.exception("Model preload failed; will retry on first connection")
    yield


app = FastAPI(title="VoxFlow AI", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(system.router)
app.include_router(languages.router)
app.include_router(transcriptions.router)


@app.websocket("/ws/transcribe")
async def ws_transcribe(ws: WebSocket):
    # Origin check (browsers always send Origin; CORS middleware does not cover WebSockets).
    origin = ws.headers.get("origin")
    if origin and origin not in settings.cors_origin_list and "*" not in settings.cors_origin_list:
        await ws.close(code=1008)
        return
    await transcribe_endpoint(ws)


@app.exception_handler(SQLAlchemyError)
async def db_error(_: Request, exc: SQLAlchemyError):
    log.exception("Database error")
    return JSONResponse({"detail": "Database error"}, status_code=500)


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception):
    log.exception("Unhandled error")
    return JSONResponse({"detail": "Internal server error"}, status_code=500)
