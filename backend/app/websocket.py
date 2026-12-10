
"""WebSocket protocol for live transcription.

Client -> server
  text   {"type":"start","language":"auto|en|hi|hinglish","model":"small"}
  binary raw PCM16 little-endian, mono, 16 kHz frames
  text   {"type":"stop"}

Server -> client
  {"type":"ready","device":...}
  {"type":"partial","text":...,"language":...,"segment_id":n}
  {"type":"final","text":...,"language":...,"segment_id":n}
  {"type":"languages","languages":[...],"mixed":bool,"switches":n}
  {"type":"error","message":...}
  {"type":"done","duration":seconds}
"""
import asyncio
import json
import logging

from fastapi import WebSocket, WebSocketDisconnect

from .audio_service import AudioValidationError, pcm16_to_float32
from .languages import is_valid_mode
from .config import get_settings
from .transcription_service import (
    ALLOWED_MODELS,
    StreamingSession,
    ensure_models,
    get_transcriber,
)

log = logging.getLogger("voxflow.ws")


async def _send(ws: WebSocket, payload: dict) -> bool:
    try:
        await ws.send_json(payload)
        return True
    except Exception:  # client gone
        return False


async def transcribe_endpoint(ws: WebSocket) -> None:
    s = get_settings()
    await ws.accept()
    session: StreamingSession | None = None
    worker: asyncio.Task | None = None
    stop = asyncio.Event()
    wake = asyncio.Event()

    async def run_worker() -> None:
        assert session is not None
        while not stop.is_set():
            await wake.wait()
            wake.clear()
            while session.ready() and not stop.is_set():
                try:
                    events = await asyncio.to_thread(session.step)
                except Exception:  # noqa: BLE001
                    log.exception("Transcription step failed")
                    await _send(
                        ws,
                        {
                            "type": "error",
                            "message": "Transcription failed on the server.",
                        },
                    )
                    stop.set()
                    return

                for event in events:
                    if not await _send(ws, event):
                        stop.set()
                        return

    try:
        # --- handshake ---
        try:
            first = await asyncio.wait_for(ws.receive_text(), timeout=15)
            start = json.loads(first)

            if not isinstance(start, dict):
                raise ValueError("Start message must be a JSON object")

            if start.get("type") != "start":
                raise ValueError

        except (
            asyncio.TimeoutError,
            ValueError,
            json.JSONDecodeError,
        ):
            await _send(
                ws,
                {
                    "type": "error",
                    "message": "Expected a JSON 'start' message first.",
                },
            )
            await ws.close(code=1003)
            return

        lang = start.get("language", "auto")
        model = start.get("model") or s.whisper_model

        if not is_valid_mode(str(lang)) or model not in ALLOWED_MODELS:
            await _send(
                ws,
                {
                    "type": "error",
                    "message": "Unsupported language or model.",
                },
            )
            await ws.close(code=1003)
            return

        try:
            await asyncio.to_thread(ensure_models, model)
        except Exception:  # noqa: BLE001
            log.exception("Model load failed")
            await _send(
                ws,
                {
                    "type": "error",
                    "message": "Speech model could not be loaded.",
                },
            )
            await ws.close(code=1011)
            return

        session = StreamingSession(lang, model)

        await _send(
            ws,
            {
                "type": "ready",
                "device": get_transcriber().device,
                "model": model,
            },
        )

        worker = asyncio.create_task(run_worker())

        # --- receive loop ---
        while not stop.is_set():
            msg = await ws.receive()

            if msg["type"] == "websocket.disconnect":
                break

            if msg.get("bytes") is not None:
                data = msg["bytes"]

                if len(data) > s.max_audio_chunk_bytes:
                    await _send(
                        ws,
                        {"type": "error", "message": "Audio chunk too large."},
                    )
                    await ws.close(code=1009)
                    break

                try:
                    session.append(pcm16_to_float32(data))
                except AudioValidationError as e:
                    await _send(
                        ws,
                        {"type": "error", "message": str(e)},
                    )
                    continue

                if session.duration > s.max_session_seconds:
                    await _send(
                        ws,
                        {
                            "type": "error",
                            "message": "Maximum session length reached.",
                        },
                    )
                    break

                wake.set()

            elif msg.get("text") is not None:
                try:
                    ctrl = json.loads(msg["text"])
                except json.JSONDecodeError:
                    await _send(
                        ws,
                        {
                            "type": "error",
                            "message": "Invalid JSON control message.",
                        },
                    )
                    continue

                if isinstance(ctrl, dict) and ctrl.get("type") == "stop":
                    break

        # --- graceful stop ---
        stop.set()
        wake.set()

        if worker:
            await worker

        if session:
            try:
                events = await asyncio.to_thread(session.step, True)
                for event in events:
                    await _send(ws, event)
            except Exception:  # noqa: BLE001
                log.exception("Flush failed")

            await _send(
                ws,
                {
                    "type": "done",
                    "duration": round(session.duration, 2),
                    "summary": session.summary(),
                },
            )

        await ws.close()

    except WebSocketDisconnect:
        log.info("Client disconnected")

    except RuntimeError:
        log.info("WebSocket closed during receive")

    except Exception:  # noqa: BLE001
        log.exception("Unhandled WebSocket error")
        await _send(
            ws,
            {"type": "error", "message": "Internal server error."},
        )

    finally:
        stop.set()
        wake.set()

        if worker and not worker.done():
            worker.cancel()
