"""Faster-Whisper wrapper + chunked near-real-time streaming session.

Faster-Whisper (CTranslate2) decodes whole audio windows, it has no true token
streaming. We emulate low-latency streaming by re-decoding a growing rolling
buffer about once per second:
  * the text of the current (unfinished) utterance is emitted as PARTIAL;
  * once the speaker pauses (trailing silence) or the buffer gets too long the
    text is emitted as FINAL and the audio is dropped from the buffer, so words
    are never decoded twice;
  * when force-finalizing a long buffer only the already-stable segments are
    committed; the last (possibly cut-off) segment stays in the buffer.
"""
import logging
import re
import threading
import zlib
from dataclasses import dataclass
from typing import List, Optional

import numpy as np

from collections import OrderedDict

from . import languages as langs
from .audio_service import SAMPLE_RATE, has_speech, speech_seconds, trailing_silence_seconds
from .config import get_settings
from .codeswitch import Word, join as join_words, refine as refine_words
from .langid_service import MIN_SPEECH, LanguageTracker

log = logging.getLogger("voxflow.asr")

ALLOWED_MODELS = {"auto", "tiny", "base", "small", "medium", "large-v3", "distil-large-v3"}
ALLOWED_LANGUAGES = langs.SPECIAL_MODES | set(langs.WHISPER_CODES)

# Romanised Hinglish prompt nudges Whisper to output Latin script for code-switched speech.
HINGLISH_PROMPT = "Haan, kal subah meeting hai, please email bhej dena. Hum client ke saath deadline discuss karenge, theek hai?"

# Typical Whisper hallucinations on near-silence.
_HALLUCINATIONS = {"thank you.", "thanks for watching!", "thank you for watching.", "you", "bye."}


@dataclass
class Segment:
    start: float
    end: float
    text: str


@dataclass
class DecodeResult:
    segments: List[Segment]
    language: Optional[str]
    language_probability: float


WHISPER_CTX = 448   # decoder context: prompt tokens + generated tokens must fit


def estimate_tokens(text: str) -> int:
    """Rough token count: byte-level BPE needs ~3 tokens per Indic character, ~0.3 per Latin char."""
    non_latin = sum(1 for c in text if ord(c) > 0x24F)
    return min(223, int(non_latin * 3 + (len(text) - non_latin) / 3) + 6)   # Whisper keeps at most 223 prompt tokens


def max_new_tokens_for(prompt: Optional[str]) -> int:
    """Output budget = context - prompt - safety margin (capped by WHISPER_MAX_NEW_TOKENS)."""
    used = estimate_tokens(prompt) if prompt else 0
    return max(64, min(get_settings().whisper_max_new_tokens, WHISPER_CTX - used - 8))


def _register_nvidia_pip_dlls() -> None:
    """Make cuBLAS/cuDNN installed via pip (nvidia-cublas-cu12, nvidia-cudnn-cu12) discoverable.
    Only relevant on Windows; on Linux they are found via the loader/LD_LIBRARY_PATH."""
    import os
    import sys

    if os.name != "nt":
        return
    for base in sys.path:
        root = os.path.join(base, "nvidia")
        if os.path.isdir(root):
            for pkg in os.listdir(root):
                b = os.path.join(root, pkg, "bin")
                if os.path.isdir(b):
                    os.add_dll_directory(b)
                    os.environ["PATH"] = b + os.pathsep + os.environ.get("PATH", "")


class Transcriber:
    """Lazy-loading wrapper around faster_whisper.WhisperModel with GPU->CPU fallback.
    Keeps up to `max_loaded_models` models in memory (LRU) so language routing can use a
    different model per language without reloading on every utterance."""

    def __init__(self) -> None:
        self._model = None            # most recently used model
        self._name: Optional[str] = None
        self.device: Optional[str] = None
        self._cache: "OrderedDict[str, object]" = OrderedDict()
        self._load_lock = threading.Lock()
        self._infer_lock = threading.Lock()

    @property
    def loaded(self) -> bool:
        return self._model is not None

    @property
    def loaded_models(self) -> List[str]:
        return list(self._cache)

    def load(self, name: Optional[str] = None) -> None:
        s = get_settings()
        name = name or s.whisper_model
        if self._model is not None and self._name == name:
            return
        with self._load_lock:
            if name in self._cache:
                self._cache.move_to_end(name)
                self._model, self._name = self._cache[name], name
                return
            _register_nvidia_pip_dlls()
            from faster_whisper import WhisperModel

            devices = [s.whisper_device] if s.whisper_device != "auto" else ["cuda", "cpu"]
            last_err: Exception | None = None
            for dev in devices:
                ctype = s.whisper_compute_type
                if ctype == "auto":
                    # medium/large in float16 do not fit small (4 GB) GPUs next to a second model
                    big = name.startswith(("medium", "large", "distil-large"))
                    ctype = ("int8_float16" if big else "float16") if dev == "cuda" else "int8"
                try:
                    log.info("Loading Whisper '%s' on %s (%s)", name, dev, ctype)
                    model = WhisperModel(name, device=dev, compute_type=ctype, download_root=s.whisper_model_dir or None)
                    if dev == "cuda":  # smoke test: missing cuBLAS/cuDNN only fails at inference time
                        list(model.transcribe(np.zeros(SAMPLE_RATE, dtype=np.float32))[0])
                    self._cache[name] = model
                    while len(self._cache) > max(1, s.max_loaded_models):
                        old, _ = self._cache.popitem(last=False)
                        log.info("Unloading model '%s' (LRU)", old)
                    self._model, self._name, self.device = model, name, f"{dev}/{ctype}"
                    log.info("Whisper ready on %s", self.device)
                    return
                except Exception as e:  # noqa: BLE001
                    last_err = e
                    log.warning("Whisper load on %s failed: %s", dev, e)
            raise RuntimeError(f"Could not load Whisper model '{name}': {last_err}")

    def _get(self, name: Optional[str]):
        if name is None or (name == self._name and self._model is not None):
            if self._model is None:
                self.load(name)
            return self._model
        self.load(name)
        return self._model

    def detect(self, audio: np.ndarray, model: Optional[str] = None) -> dict:
        """Whisper language-ID probabilities {code: p} over ALL Whisper languages for this audio."""
        m = self._get(model)
        with self._infer_lock:
            _, _, all_probs = m.detect_language(audio)
        return {k: float(v) for k, v in all_probs}

    def transcribe(
        self, audio: np.ndarray, language: str = "auto", prompt: Optional[str] = None, model: Optional[str] = None
    ) -> DecodeResult:
        whisper = self._get(model)
        lang = None
        if language == "hinglish":
            # Roman-script Hindi-English mix. Do NOT force language="hi": the Hindi decoder
            # writes English words phonetically ("complete" -> "kambit") and collapses into
            # repetition loops on English-dominant speech (which is_garbage then drops, leaving
            # an empty transcript). The "en" token selects Latin-script output; the Roman
            # Hinglish prompt keeps Hindi words as Hindi (verified: pure Hindi is NOT translated).
            lang = "en"
            prompt = HINGLISH_PROMPT + (" " + prompt if prompt else "")
        elif language in langs.BY_CODE and langs.BY_CODE[language].whisper:
            lang = language
        with self._infer_lock:
            segs, info = whisper.transcribe(
                audio,
                language=lang,
                beam_size=get_settings().whisper_beam_size,
                initial_prompt=prompt or None,
                vad_filter=True,
                vad_parameters={"min_silence_duration_ms": 400},
                condition_on_previous_text=False,
                temperature=0.0,
                no_speech_threshold=0.6,
                max_new_tokens=max_new_tokens_for(prompt),
            )
            out = []
            for s in segs:
                t = s.text.strip()
                reason = self._reject_reason(t, s)
                if reason:
                    if t:
                        log.warning("Dropped segment (%s, lp=%.2f, ns=%.2f): %.80s", reason, s.avg_logprob, s.no_speech_prob, t)
                    continue
                out.append(Segment(s.start, s.end, t))
        return DecodeResult(out, info.language, float(info.language_probability))


    def words(self, audio: np.ndarray, language: str, prompt: Optional[str] = None, model: Optional[str] = None) -> List[Word]:
        """Word-level decode (timestamps + probabilities), same filters as `transcribe`."""
        whisper = self._get(model)
        with self._infer_lock:
            segs, _ = whisper.transcribe(
                audio, language=language, beam_size=get_settings().whisper_beam_size, initial_prompt=prompt or None,
                vad_filter=True, vad_parameters={"min_silence_duration_ms": 400}, condition_on_previous_text=False,
                temperature=0.0, no_speech_threshold=0.6, max_new_tokens=max_new_tokens_for(prompt), word_timestamps=True)
            out: List[Word] = []
            for sg in segs:
                if self._reject_reason(sg.text.strip(), sg) is None:
                    out += [Word(w.word, w.start, w.end, float(w.probability)) for w in (sg.words or [])]
        return out

    @staticmethod
    def _reject_reason(t: str, s) -> Optional[str]:
        if not t:
            return "empty"
        if t.lower() in _HALLUCINATIONS:
            return "hallucination"
        if s.no_speech_prob > 0.8:
            return "no-speech"
        if is_garbage(t, s.avg_logprob):
            return "garbage/repetition"
        if _is_prompt_echo(t):
            return "prompt-echo"
        return None


_transcriber = Transcriber()


def get_transcriber() -> Transcriber:
    return _transcriber


def _is_prompt_echo(text: str) -> bool:
    """Whisper sometimes parrots the initial prompt on noise; drop such segments."""
    n = re.sub(r"[^\w ]", "", text.lower()).strip()
    return len(n.split()) >= 5 and n in re.sub(r"[^\w ]", "", HINGLISH_PROMPT.lower())


def is_garbage(text: str, avg_logprob: float) -> bool:
    """Detect Whisper repetition loops / very low-confidence output (typical on noise)."""
    toks = text.split()
    if avg_logprob < -1.2:
        return True
    if len(toks) >= 8 and len(set(toks)) / len(toks) < 0.25:
        return True
    raw = text.encode("utf-8")
    return len(raw) >= 40 and len(raw) / len(zlib.compress(raw)) > 2.4


_word = re.compile(r"\S+")


def _norm(w: str) -> str:
    return re.sub(r"[^\w]", "", w.lower())


def strip_overlap(committed_tail: str, new_text: str, max_words: int = 12) -> str:
    """Remove a prefix of `new_text` that repeats the end of `committed_tail`."""
    a = committed_tail.split()[-max_words:]
    b = new_text.split()
    for n in range(min(len(a), len(b)), 0, -1):
        if [_norm(x) for x in a[-n:]] == [_norm(x) for x in b[:n]] and any(_norm(x) for x in b[:n]):
            return " ".join(b[n:])
    return new_text


HEAVY_SCRIPTS = {"Kannada", "Telugu", "Malayalam", "Tamil", "Bengali", "Gujarati", "Gurmukhi", "Odia"}


def models_for_session(model: Optional[str]) -> List[str]:
    """Concrete models a session needs. "auto" = LID model + every routed model (all kept loaded)."""
    st = get_settings()
    if model != "auto":
        return [model or st.whisper_model]
    names = [st.lid_model] + [m.strip() for m in st.route_models.split(",") if m.strip()]
    return list(dict.fromkeys(names))


def ensure_models(model: Optional[str]) -> None:
    tr = get_transcriber()
    for name in models_for_session(model):
        tr.load(name)


def route_model(language: Optional[str], default: Optional[str]) -> Optional[str]:
    """Which model decodes `language`.
    explicit LANGUAGE_MODEL_ROUTES (JSON) > measured auto-routing when the session model is "auto"
    > the session model."""
    import json

    st = get_settings()
    try:
        routes = json.loads(st.language_model_routes or "{}")
    except ValueError:
        routes = {}
    if language in routes:
        return routes[language]
    if default == "auto":
        table = langs.auto_routes([m.strip() for m in st.route_models.split(",")])
        return table.get(language or "", st.route_models.split(",")[0].strip())
    return default


class StreamingSession:
    """Per-WebSocket state machine. Feed PCM with `append`, call `step` repeatedly.

    language == "auto": per-utterance language ID (LanguageTracker) decides the decoding language;
    any other value is a manual choice ("hinglish" = Roman-script Hindi/English)."""

    def __init__(self, language: str = "auto", model: Optional[str] = None) -> None:
        self.s = get_settings()
        self.language = language
        self.model = model
        self.lid_model = get_settings().lid_model if model == "auto" else model
        self.buffer = np.zeros(0, dtype=np.float32)
        self.total_samples = 0
        self._since_decode = 0
        self.committed = ""          # all finalized text
        self.segment_id = 0
        self.last_partial = ""
        self.tracker = LanguageTracker(list(langs.WHISPER_CODES))
        self._script = {c: l.script for c, l in langs.BY_CODE.items()}
        self._latin_total = 0
        self._last_summary: Optional[dict] = None
        self._lid_at = 0.0
        self._last_final_lang: Optional[str] = None
        self._ctx = ""                # finalized text of the CURRENT language run, used as decoder context
        self._info: dict = {"language": None if language == "auto" else language}

    @property
    def duration(self) -> float:
        return self.total_samples / SAMPLE_RATE

    def append(self, pcm: np.ndarray) -> None:
        self.buffer = np.concatenate([self.buffer, pcm])
        self.total_samples += len(pcm)
        self._since_decode += len(pcm)

    def ready(self) -> bool:
        return self._since_decode >= self.s.partial_interval_seconds * SAMPLE_RATE

    # -- language resolution --------------------------------------------------------
    def _resolve(self, snap: np.ndarray, speech_s: float) -> tuple[str, dict]:
        if self.language != "auto":
            return self.language, {"language": self.language, "confidence": None, "uncertain": False,
                                   "alternatives": [], "smoothed": False, "source": "selected"}
        tr = get_transcriber()
        if speech_s >= MIN_SPEECH and self.tracker.observations < 3 and speech_s - self._lid_at >= 1.0:
            self.tracker.observe(tr.detect(snap, self.lid_model), speech_s)
            self._lid_at = speech_s
        d = self.tracker.current()
        info = d.as_dict(); info["source"] = "detected"
        return d.language or "auto", info

    def summary(self) -> dict:
        if self.language == "auto":
            return self.tracker.summary(self._script)
        if self.language == "hinglish":
            return {"languages": [{"language": "hinglish", "source": "selected"}], "mixed": True, "switches": 0,
                    "uncertain": False, "segments": self.segment_id}
        langs_out = [{"language": self.language, "source": "selected"}]
        mixed = False
        if self._latin_total >= 1 and self._script.get(self.language) != "Latin":
            langs_out.append({"language": "en", "source": "text", "english_words": self._latin_total}); mixed = True
        return {"languages": langs_out, "mixed": mixed, "switches": 0, "uncertain": False, "segments": self.segment_id}

    def step(self, force_final: bool = False) -> List[dict]:
        """Decode the rolling buffer. Blocking - call from a worker thread."""
        self._since_decode = 0
        snap = self.buffer.copy()
        n = len(snap)
        if n < SAMPLE_RATE // 4:
            return []
        if not has_speech(snap, self.s.silence_rms_threshold):
            # Pure silence: keep only a short tail so the buffer cannot grow unbounded.
            keep = SAMPLE_RATE // 2
            if n > keep:
                self.buffer = self.buffer[n - keep :]
            return self._clear_partial()

        speech_s = speech_seconds(snap, self.s.silence_rms_threshold)
        if self.language == "auto" and not force_final and speech_s < MIN_SPEECH and self.tracker.observations == 0:
            return []   # not enough speech to identify the language; decoding now risks wrong-language/translated text
        decode_lang, info = self._resolve(snap, speech_s)
        self._info = info
        # Context prompt only within the SAME language: carrying e.g. English context into Kannada
        # speech makes Whisper repeat the English sentence instead of transcribing.
        heavy = self._script.get(info.get("language")) in HEAVY_SCRIPTS
        # Byte-level tokenisation makes Indic text token-hungry: skip context for them (it would halve the output budget).
        tail = self._ctx[-200:] if self._ctx and not heavy and self._last_final_lang == info.get("language") else None
        res = get_transcriber().transcribe(snap, decode_lang, tail, model=route_model(info.get("language"), self.model))
        if not res.segments:
            return self._clear_partial()

        dur = n / SAMPLE_RATE
        silence = trailing_silence_seconds(snap, self.s.silence_rms_threshold)
        events: List[dict] = []

        if force_final or silence >= self.s.silence_finalize_seconds:
            rtext, nen = self._refined(snap, decode_lang, tail, info)
            events += self._final(rtext or " ".join(s.text for s in res.segments), speech_s, nen)
            self.buffer = self.buffer[n:]
        elif dur >= (self.s.heavy_script_buffer_seconds if heavy else self.s.max_buffer_seconds):
            if len(res.segments) > 1:
                stable, last = res.segments[:-1], res.segments[-1]
                events += self._final(" ".join(s.text for s in stable), speech_s)
                cut = max(int((last.start - 0.1) * SAMPLE_RATE), 0)
                self.buffer = self.buffer[cut:]
                events += self._partial(last.text)
            else:
                rtext, nen = self._refined(snap, decode_lang, tail, info)
                events += self._final(rtext or res.segments[0].text, speech_s, nen)
                self.buffer = self.buffer[n:]
        else:
            events += self._partial(" ".join(s.text for s in res.segments))
        return events

    def _refined(self, snap: np.ndarray, lang: str, tail: Optional[str], info: dict) -> tuple[Optional[str], int]:
        """Keep English words in Latin script inside native-language speech (final text only).
        Returns (refined text or None, number of English-verified words)."""
        script = self._script.get(lang)
        if not self.s.codeswitch_refine or lang in ("auto", "en", "hinglish") or script in (None, "Latin"):
            return None, 0
        try:
            tr = get_transcriber()
            model = route_model(info.get("language"), self.model)
            native = tr.words(snap, lang, tail, model)
            english = tr.words(snap, "en", None, model)
            words, replaced, confirmed = refine_words(native, english, script)
            return (join_words(words) if replaced else None), replaced + confirmed
        except Exception:  # noqa: BLE001  - refinement is best-effort, never break the stream
            log.exception("Code-switch refinement failed")
            return None, 0

    # -- event builders -------------------------------------------------
    def _lang_fields(self) -> dict:
        i = self._info
        return {"language": i.get("language"), "language_info": i}

    def _clear_partial(self) -> List[dict]:
        if self.last_partial:
            self.last_partial = ""
            return [{"type": "partial", "text": "", **self._lang_fields()}]
        return []

    def _partial(self, text: str) -> List[dict]:
        text = strip_overlap(self.committed, text)
        if text == self.last_partial:
            return []
        self.last_partial = text
        return [{"type": "partial", "text": text, "segment_id": self.segment_id, **self._lang_fields()}]

    def _final(self, text: str, speech_s: float = 0.0, english_words: int = 0) -> List[dict]:
        text = strip_overlap(self.committed, text).strip()
        self.last_partial = ""
        if not text:
            self.tracker._reset(); self._lid_at = 0.0
            return [{"type": "partial", "text": "", **self._lang_fields()}]
        if self.language == "auto":
            self._info = {**self.tracker.commit(speech_s, text, english_words).as_dict(), "source": "detected"}
        else:
            self._latin_total += english_words
        self.committed = (self.committed + " " + text).strip()
        cur = self._info.get("language")
        self._ctx = (self._ctx + " " + text).strip() if cur == self._last_final_lang else text
        self._last_final_lang = cur
        self._lid_at = 0.0
        sid = self.segment_id
        self.segment_id += 1
        ev = [{"type": "final", "text": text, "segment_id": sid, **self._lang_fields()}]
        summ = self.summary()
        if summ != self._last_summary:
            self._last_summary = summ
            ev.append({"type": "languages", **summ})
        return ev
