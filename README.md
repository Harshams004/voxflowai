# VoxFlow AI – Real-Time Speech to Text

VoxFlow AI turns microphone speech into text **while you are still speaking**. It identifies the spoken language automatically, reports
**mixed-language speech** (e.g. Kannada + English) and changes of language during a recording, and is honest about which of India's 22 scheduled
languages + English it can actually transcribe (see [Multilingual support](#multilingual-support)). Audio is streamed from the browser to a FastAPI
backend over a WebSocket, transcribed by **Faster-Whisper** (multilingual Whisper, default `small`), and the
results can be saved to PostgreSQL and managed from a dashboard (search, filter, edit, delete, download).

> No browser speech API, no mocked text: every word shown comes from Faster-Whisper running on the backend.

## Features

- Live transcription over WebSocket, with **partial** (italic, may still change) and **final** (stable) text shown separately
- **Auto-detect** (per utterance, with confidence, smoothing and an explicit *"Language detection uncertain"* state) or choose a language manually; Hinglish (Roman) mode kept
- Mixed-language reporting: "Detected languages: Kannada + English · Status: Mixed language", language changes tracked in order
- Native scripts preserved; English words inside Indian-language speech kept in Latin script (verified, never translated)
- Language list and reliability come from the backend (`GET /api/languages`), derived from measurements, not hard-coded claims
- Waveform visualisation, timer, status indicator, microphone-permission and error handling
- Copy, Save, Clear, Download as TXT
- Dashboard: total transcriptions, recording sessions, words, audio time, recent history, Quick Start
- History: search (title + content), date range filter, newest/oldest sort, pagination, view/edit/delete (with confirmation), per-item TXT download
- Settings: Whisper model, default language, echo cancellation, noise suppression, auto-save
- GPU (CUDA) when usable, automatic CPU fallback
- Raw audio is **never stored** – only text is persisted

## Tech stack

| Layer | Tech |
|---|---|
| Frontend | React 19, Vite, TypeScript, Tailwind CSS v4, Lucide, Axios, React Router |
| Backend | Python, FastAPI, WebSockets, SQLAlchemy 2, Pydantic v2, Alembic |
| Database | PostgreSQL 16 (pg_trgm indexes for search) |
| ASR | Faster-Whisper (CTranslate2), multilingual Whisper `small` by default |

## Architecture

```
Browser                                              FastAPI backend
┌────────────────────────────┐   PCM16 16 kHz     ┌──────────────────────────────────────┐
│ getUserMedia               │  binary frames     │ /ws/transcribe                       │
│  └ AudioWorklet (downsample│ ─────────────────► │  StreamingSession (rolling buffer)   │
│    + Int16, 100 ms frames) │   (every 100 ms)   │   └ Faster-Whisper (thread, locked)  │
│ React UI: partial / final  │ ◄───────────────── │  partial / final JSON events         │
└─────────────┬──────────────┘   JSON events      └──────────────────────────────────────┘
              │ REST (Axios)                       ┌──────────────────────────────────────┐
              └──────────────────────────────────► │ /api/transcriptions … → PostgreSQL   │
                                                   └──────────────────────────────────────┘
```

Backend layout (`backend/app/`): `main.py`, `config.py`, `database.py`, `models.py`, `schemas.py`, `crud.py`,
`websocket.py`, `transcription_service.py`, `audio_service.py`, `routes/` (REST). Migrations: `backend/alembic/`.

### How near-real-time transcription works (and its limits)

Faster-Whisper decodes complete audio windows; it has **no token-level streaming**. VoxFlow therefore uses
chunk-based near-real-time decoding:

1. The browser sends ~100 ms PCM frames continuously (no waiting for Stop).
2. About once per second the server re-decodes the current rolling buffer and emits a **partial** result
   (the text of the utterance in progress; each partial replaces the previous one).
3. When the speaker pauses (≥0.8 s silence) the buffer is decoded one last time and emitted as **final**; the audio
   is then dropped, so no audio is decoded twice. If someone talks for >15 s without a pause, all but the last
   segment are finalised and the last segment's audio stays in the buffer, so words at the cut are not lost.
4. The previous ~200 characters of finalised text are passed to Whisper as prompt context, and a word-level overlap
   stripper removes any repeated words, so text is not duplicated across segments.
5. An energy gate skips silent audio (avoids Whisper hallucinations) and Whisper's own VAD filter is enabled.

**Limitations**
- Latency = decode time of the buffer. On a GPU this is well under a second; on CPU with `small` it is several seconds
  (see *Measured behaviour*). Use `base`/`tiny` for lower CPU latency.
- Partial text can be revised as more context arrives (that is why it is shown differently from final text).
- In *Auto* mode Whisper writes Hindi in Devanagari and transliterates English loanwords into Devanagari
  (e.g. "मीटिंग"). Choose **Hinglish** in Settings for Roman-script output that keeps English words
  ("meeting", "project") as English. Hinglish mode uses Hindi decoding with a Roman prompt – spelling of
  Hindi words in Roman script is approximate.
- Language detection is per utterance, not per word; very short utterances can be mis-detected.
- Single GPU/CPU model instance: concurrent users are serialised (fine for an MVP; scale with more workers/GPUs).
- No authentication in the MVP (see *Adding auth*).

### Measured behaviour (dev laptop, RTX 3050 Laptop GPU, Whisper `small`)

| Device | Result |
|---|---|
| `cuda/float16` | First words appear ~2-3 s after speech starts, then update about every second; finals at pauses |
| `cpu/int8` | Works, but each decode takes ~3-5 s on this machine, so partials lag by several seconds |

## Multilingual support

**Honest status: 15 of the 23 target languages have a Whisper model token; 8 do not (Odia, Kashmiri, Konkani, Maithili, Manipuri, Santali, Bodo, Dogri) and are shown as
"Not supported yet".** All accuracy numbers are from *synthetic* speech; **no language has been validated with native speakers.**

| Measured on synthetic speech (router: `small` for en/ta/ur, `large-v3` otherwise) | Languages |
|---|---|
| Reliable (CER <= 0.25) | English, Hindi, Kannada, Tamil, Telugu, Bengali, Marathi, Gujarati, Nepali, Urdu |
| Language **auto-detect** unreliable (confused with Hindi/other) | Marathi, Gujarati, Urdu - choose the language manually |
| Poor | Malayalam (right words, wrong script) |
| Unvalidated (token exists, no test voice) | Punjabi, Assamese, Sanskrit, Sindhi |
| Not supported | Odia, Kashmiri, Konkani, Maithili, Manipuri, Santali, Bodo, Dogri |

Exact, regenerated numbers: [docs/LANGUAGE_REPORT.md](docs/LANGUAGE_REPORT.md). Architecture, model comparison (Whisper vs IndicWhisper vs IndicConformer vs MMS ...),
language-ID/code-switching design, test plan and phased roadmap: [docs/MULTILINGUAL.md](docs/MULTILINGUAL.md).

**GPU memory:** Auto mode keeps `small` (float16) and `large-v3` (int8_float16) loaded: ~3.2 GB measured, so a 4 GB GPU is the practical minimum. On CPU use a fixed small model.
The first recording after a server start loads the models (~25 s here); set `PRELOAD_MODEL=true` to load at startup (loads the default model only).

## Installation

Prerequisites: Python 3.10+, Node 18+, Docker (for PostgreSQL), a modern browser (Chrome/Edge/Firefox/Safari).
The microphone requires `localhost` or HTTPS.

```bash
cp .env.example .env            # then edit values (see Environment variables)
docker compose up -d db         # PostgreSQL on :5432
```

### Backend

```bash
cd backend
python -m venv .venv
.venv/Scripts/activate          # Windows;  source .venv/bin/activate on macOS/Linux
pip install -r requirements.txt
alembic upgrade head            # create tables + indexes
uvicorn app.main:app --reload --port 8000
```

The Whisper model is downloaded from Hugging Face on first use (`small` ≈ 460 MB) and cached
(`~/.cache/huggingface`, or `WHISPER_MODEL_DIR`). Set `PRELOAD_MODEL=true` to load it at startup.

**GPU (optional):** with an NVIDIA GPU install the CUDA 12 libraries into the same venv:
`pip install nvidia-cublas-cu12 nvidia-cudnn-cu12` (see `backend/requirements-gpu.txt`). The backend tries CUDA first and falls
back to CPU (`int8`) automatically; `/api/health` reports the device in use.

### Frontend

```bash
cd frontend
cp .env.example .env            # VITE_API_URL=http://localhost:8000
npm install
npm run dev                     # http://localhost:5173
npm run build                   # production build in dist/
```

## Environment variables

| Variable | Where | Default | Description |
|---|---|---|---|
| `DATABASE_URL` | backend | `postgresql+psycopg://voxflow:voxflow@localhost:5432/voxflow` | SQLAlchemy URL (`postgres://` / `postgresql://` are auto-converted) |
| `POSTGRES_USER/PASSWORD/DB` | docker-compose | `voxflow` | Credentials for the local Postgres container – **change the password** |
| `CORS_ORIGINS` | backend | `http://localhost:5173` | Comma-separated allowed origins (also enforced on the WebSocket) |
| `WHISPER_MODEL` | backend | `small` | default model for REST health / fixed-model sessions |
| `ROUTE_MODELS` | backend | `small,large-v3` | models the "auto" router may choose between (per language, from measurements) |
| `LID_MODEL` | backend | `large-v3` | model used for language identification in Auto mode |
| `LANGUAGE_MODEL_ROUTES` | backend | `{}` | JSON override, e.g. `{"kn":"large-v3"}` |
| `CODESWITCH_REFINE` | backend | `true` | keep English words in Latin script inside native speech (final text) |
| `MAX_LOADED_MODELS` | backend | `2` | models kept in memory (LRU) |
| `WHISPER_DEVICE` | backend | `auto` | `auto` (CUDA→CPU), `cuda`, `cpu` |
| `WHISPER_COMPUTE_TYPE` | backend | `auto` | `float16` on GPU / `int8` on CPU when auto |
| `WHISPER_MODEL_DIR` | backend | – | Persistent model cache directory |
| `PRELOAD_MODEL` | backend | `false` | Load the model at startup |
| `LOG_LEVEL` | backend | `INFO` | |
| `VITE_API_URL` | frontend (build time) | `http://localhost:8000` | Public backend URL (`https://…`; WebSocket uses `wss://` automatically) |

No secrets are committed; `.env` is git-ignored.

## API

Interactive docs: `http://localhost:8000/docs`.

| Method | Path | Description |
|---|---|---|
| GET | `/api/health` | `{status, database, model, model_loaded, device}` – use as the health check |
| GET | `/api/transcriptions` | Query: `q`, `language` (e.g. `kn`; matches mixed `kn+en`), `date_from`, `date_to` (YYYY-MM-DD), `sort=newest\|oldest`, `page`, `page_size` (≤100) → `{items,total,page,page_size}` |
| GET | `/api/transcriptions/search` | Same as above with required `q` (title/content, case-insensitive) |
| POST | `/api/transcriptions` | `{title, content, language?, duration_seconds?}` → 201 |
| GET | `/api/transcriptions/{id}` | 404 if missing |
| PUT | `/api/transcriptions/{id}` | `{title?, content?, language?}` – word count recomputed |
| DELETE | `/api/transcriptions/{id}` | 204 |
| GET | `/api/languages?model=auto` | 23 languages with `tier` (verified/limited/poor/unvalidated/unsupported), `model_used`, `synthetic_cer`, `auto_detect_reliable`, `native_validated` (always false) |
| GET | `/api/dashboard/stats` | totals (transcriptions, sessions, words, audio seconds) + 5 most recent |

Table `transcriptions`: `id` UUID PK, `title`, `content` TEXT, `language`, `duration_seconds`, `word_count`,
`created_at`, `updated_at`; btree indexes on `created_at`, `title`, `language`; GIN trigram indexes on `title` and `content`.
A "recording session" in the stats is a saved transcription with non-zero duration (raw sessions are not stored separately).

## WebSocket: `/ws/transcribe`

1. Client → server (text): `{"type":"start","language":"auto|hinglish|<code e.g. kn>","model":"auto|small|large-v3|…"}`
2. Server → client: `{"type":"ready","device":"cuda/float16","model":"auto"}` (sent after the models are loaded)
3. Client → server (binary): raw **PCM16 little-endian, mono, 16 kHz** frames (≤256 KB each; sessions ≤30 min)
4. Server → client:
   - `{"type":"partial","text":"…","language":"kn","language_info":{language,confidence,uncertain,alternatives[],smoothed,source},"segment_id":3}` – replaces the previous partial
   - `{"type":"final","text":"…","language":"kn","language_info":{…},"segment_id":3}` – append-only, never repeated; `language_info.uncertain=true` means *do not trust the label*
   - `{"type":"languages","languages":[{language,seconds,segments,source:"audio|text"}],"mixed":true,"switches":2,"uncertain":false,"segments":3}` – recording-level summary, sent when it changes
   - `{"type":"error","message":"…"}` – safe, generic messages
5. Client → server: `{"type":"stop"}` → server flushes the rest, sends `{"type":"done","duration":s,"summary":{…}}` and closes.

In Auto mode nothing is decoded until ≥1 s of speech has been heard (language ID needs context). Final text may revise the partial (code-switch refinement runs on finals).

Disconnects, invalid frames (odd byte length, oversize), bad handshakes, unsupported languages/models and disallowed origins are handled without crashing the server.

## Tests

```bash
cd backend
pytest -q                 # REST + WebSocket tests (SQLite) and real Faster-Whisper tests on synthetic audio (needs GPU models, ~25 min)
pytest -q -k "not real and not multilingual_real"   # fast tests only (seconds)
python eval/gen_samples.py        # regenerate synthetic audio (pip install edge-tts, needs internet)
python eval/run_eval.py large-v3  # per-language CER / language-ID accuracy for a model
python eval/make_report.py        # rebuild docs/LANGUAGE_REPORT.md
python tests/ws_e2e.py tests/samples/en.wav auto   # stream a WAV in real time to a running server
```

Real-ASR tests use sample audio in `backend/tests/samples/` and `tests/samples/lang/` (English via Windows TTS; Indian languages via edge-tts neural voices). They are synthetic speech, not human recordings. They are skipped if the samples are
missing and download the Whisper `small` model on first run.

## Deployment

> This repository is **prepared** for deployment; nothing has been deployed.

**Architecture split.** The frontend is a static Vite app (Vercel). The backend (FastAPI + WebSocket + Faster-Whisper) is a long-running, stateful, GPU-hungry service and
**cannot run on Vercel** (no persistent WebSockets, no GPU, no multi-GB models). It needs a separate host. The frontend is useless until the backend URL is set.

**Database (Railway / Neon / Supabase / Render Postgres).** Create a PostgreSQL instance and copy its connection string.
Migrations run automatically when the backend container starts (`alembic upgrade head` in `backend/Dockerfile`); the `pg_trgm` extension is created by the migration.

**Backend (Docker, any host that can run it).**
1. Build from `backend/Dockerfile` (root directory `backend`).
2. Env vars: `DATABASE_URL`, `CORS_ORIGINS=https://<your-app>.vercel.app` (exact origin, no trailing slash), `WHISPER_MODEL`, `PRELOAD_MODEL=true`, and for CPU-only hosts `WHISPER_DEVICE=cpu`, `ROUTE_MODELS=small`, `LID_MODEL=small`.
3. Health check: `/api/health`. Persistent volume at `/models` so models are not re-downloaded.
4. **Sizing:** Auto mode (small + large-v3) used ~3.2 GB of GPU memory in testing; large-v3 on CPU is far too slow for live use. The Docker image installs CPU libraries only - for NVIDIA GPUs use a CUDA base image plus `requirements-gpu.txt`.
5. The backend must be reachable over **HTTPS/WSS**: a Vercel page (HTTPS) cannot open a plain `ws://` socket, and the microphone needs HTTPS.

**Frontend (Vercel).**
1. Import the GitHub repo; **Root Directory: `frontend`**; Framework: Vite; Build Command `npm run build`; Output `dist` (all auto-detected). `frontend/vercel.json` provides the SPA rewrite.
2. Set the Environment Variable **`VITE_API_URL=https://<your-backend-host>`** for Production (and Preview). It is read at **build time**; if it is missing the build silently falls back to `http://localhost:8000` and the deployed app will show "API offline". Redeploy after changing it.
3. After the first deploy, put the exact Vercel URL into the backend's `CORS_ORIGINS` and redeploy the backend (it also checks the Origin of WebSocket connections).

## Adding authentication later

All routes are registered through routers in `app/routes/` and the WebSocket in `app/websocket.py`; add a FastAPI dependency
(e.g. JWT/API-token check) to the routers and validate a token in the WebSocket handshake. `AUTH_ENABLED` / `API_TOKEN` placeholders exist in `config.py`;
a `user_id` column can be added to `transcriptions` with a new Alembic revision.

## Screenshots

Captured from a real browser run (Chrome with a fake microphone playing a Kannada -> English -> Kannada test recording):
`docs/screenshots/v2-live-mixed.png` (Live Transcription, mixed-language status), `v2-live-idle.png`, `v2-history.png`, `v2-dashboard.png`, `v2-settings.png` (language support table), `v2-mobile-live.png`.

## Kannada accuracy research

Whisper large-v3 scores CER 0.211 on 100 real Kannada recordings; AI4Bharat IndicConformer (CTC) scores 0.047 on the same audio. IndicConformer is **not integrated yet** - see
[docs/KANNADA_BENCHMARK.md](docs/KANNADA_BENCHMARK.md) for results, caveats (read speech only, digits written as words, no punctuation, no streaming) and the conditions for integration.
