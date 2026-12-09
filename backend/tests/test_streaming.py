import json
import wave
from pathlib import Path

import numpy as np
import pytest

from app.transcription_service import StreamingSession, strip_overlap

SAMPLES = Path(__file__).parent / "samples"


def test_strip_overlap():
    assert strip_overlap("hello world how are", "how are you today") == "you today"
    assert strip_overlap("abc", "def") == "def"
    assert strip_overlap("same words", "same words") == ""


def test_ws_rejects_bad_handshake(client):
    with client.websocket_connect("/ws/transcribe") as ws:
        ws.send_text("not json")
        msg = ws.receive_json()
        assert msg["type"] == "error"


def test_ws_rejects_unsupported_language(client):
    with client.websocket_connect("/ws/transcribe") as ws:
        ws.send_text(json.dumps({"type": "start", "language": "klingon"}))
        assert ws.receive_json()["type"] == "error"


def test_ws_connect_and_validate_audio(client, monkeypatch):
    from app import websocket as wsmod

    class Fake:
        device = "cpu/int8"
        loaded = True

        def load(self, name=None):
            pass

    monkeypatch.setattr(wsmod, "get_transcriber", lambda: Fake())
    monkeypatch.setattr(wsmod, "ensure_models", lambda m: None)
    with client.websocket_connect("/ws/transcribe") as ws:
        ws.send_text(json.dumps({"type": "start", "language": "auto"}))
        assert ws.receive_json()["type"] == "ready"
        ws.send_bytes(b"\x01\x02\x03")  # odd length -> invalid PCM16
        assert ws.receive_json()["type"] == "error"
        ws.send_bytes(b"\x00" * (300 * 1024))  # over size limit
        assert ws.receive_json()["type"] == "error"


def test_ws_graceful_stop(client, monkeypatch):
    from app import websocket as wsmod

    class Fake:
        device = "cpu/int8"
        loaded = True

        def load(self, name=None):
            pass

    monkeypatch.setattr(wsmod, "get_transcriber", lambda: Fake())
    monkeypatch.setattr(wsmod, "ensure_models", lambda m: None)
    with client.websocket_connect("/ws/transcribe") as ws:
        ws.send_text(json.dumps({"type": "start"}))
        assert ws.receive_json()["type"] == "ready"
        ws.send_text(json.dumps({"type": "stop"}))
        assert ws.receive_json()["type"] == "done"


def _read_wav(p: Path) -> np.ndarray:
    with wave.open(str(p)) as w:
        assert w.getframerate() == 16000 and w.getnchannels() == 1
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768


@pytest.mark.skipif(not (SAMPLES / "en.wav").exists(), reason="no sample audio")
def test_real_transcription_streaming_en():
    """Real Faster-Whisper run: stream a sample in 100 ms frames, expect partial + final text."""
    audio = _read_wav(SAMPLES / "en.wav")
    audio = np.concatenate([audio, np.zeros(16000 * 2, dtype=np.float32)])
    sess = StreamingSession("auto")
    events = []
    step = 1600
    for i in range(0, len(audio), step):
        sess.append(audio[i : i + step])
        if sess.ready():
            events += sess.step()
    events += sess.step(force_final=True)
    finals = [e for e in events if e["type"] == "final"]
    assert any(e["type"] == "partial" and e["text"] for e in events)
    text = " ".join(e["text"] for e in finals).lower()
    print("TRANSCRIPT:", text)
    assert len(text.split()) >= 3
    # no segment repeated verbatim
    assert len({e["text"] for e in finals}) == len(finals)


def _stream(name: str, language: str):
    audio = _read_wav(SAMPLES / name)
    audio = np.concatenate([audio, np.zeros(16000 * 2, dtype=np.float32)])
    sess = StreamingSession(language)
    events = []
    for i in range(0, len(audio), 1600):
        sess.append(audio[i : i + 1600])
        if sess.ready():
            events += sess.step()
    events += sess.step(force_final=True)
    return " ".join(e["text"] for e in events if e["type"] == "final"), events


@pytest.mark.skipif(not (SAMPLES / "hi.wav").exists(), reason="no sample audio")
def test_real_transcription_hindi():
    text, events = _stream("hi.wav", "auto")
    print("HINDI:", text)
    assert any("\u0900" <= ch <= "\u097f" for ch in text)  # Devanagari output
    assert any(e.get("language") == "hi" for e in events)


@pytest.mark.skipif(not (SAMPLES / "mix.wav").exists(), reason="no sample audio")
def test_real_transcription_mixed_auto_keeps_english_latin():
    """Auto mode: Hindi detected, native words in Devanagari, English words (meeting, project, report) in Latin."""
    text, events = _stream("mix.wav", "auto")
    print("MIXED-AUTO:", text)
    assert any(e.get("language") == "hi" for e in events)
    assert _has_devanagari(text)
    assert sum(w in text.lower() for w in ("meeting", "project", "report", "please")) >= 3


@pytest.mark.skipif(not (SAMPLES / "mix.wav").exists(), reason="no sample audio")
def test_real_transcription_hinglish_roman():
    """Hinglish mode: Roman-script output with English words preserved."""
    text, _ = _stream("mix.wav", "hinglish")
    print("HINGLISH:", text)
    low = text.lower()
    assert sum(w in low for w in ("meeting", "project", "presentation", "report")) >= 3


# ---------------------------------------------------------------------------
# Real Faster-Whisper: mode separation (English / Hindi / Hinglish)
# ---------------------------------------------------------------------------
def _has_devanagari(t: str) -> bool:
    return any("ऀ" <= c <= "ॿ" for c in t)


def _need(*names):
    return pytest.mark.skipif(not all((SAMPLES / n).exists() for n in names), reason="no sample audio")


@_need("en.wav")
def test_real_english_mode_stays_english():
    text, _ = _stream("en.wav", "en")
    assert not _has_devanagari(text) and "weather" in text.lower()


@_need("hi.wav")
def test_real_hindi_mode_is_devanagari():
    text, _ = _stream("hi.wav", "hi")
    print("HI:", text)
    assert _has_devanagari(text)


@_need("h1.wav")
def test_real_hinglish_hindi_dominant_keeps_english_words():
    """Regression: 'complete' must not become 'kambit'; Hindi stays Roman."""
    text, _ = _stream("h1.wav", "hinglish")
    print("H1:", text)
    low = text.lower()
    assert not _has_devanagari(text)
    assert "complete" in low and "college project" in low and "presentation" in low
    assert "kambit" not in low and "aaj" in low


@_need("h2.wav", "h2b.wav")
@pytest.mark.parametrize("name", ["h2.wav", "h2b.wav"])
def test_real_hinglish_english_dominant_not_empty(name):
    """Regression: English sentence in Hinglish mode used to yield an EMPTY transcript
    (forced Hindi decoder -> repetition loop -> dropped by the garbage filter)."""
    text, events = _stream(name, "hinglish")
    print("H2:", text)
    low = text.lower()
    assert text.strip(), "transcript must not be empty"
    assert not _has_devanagari(text)
    for w in ("please", "complete", "project", "final report"):
        assert w in low
    assert any(e["type"] == "partial" and e["text"] for e in events)


@_need("h3.wav")
def test_real_hinglish_code_switch_roman():
    text, _ = _stream("h3.wav", "hinglish")
    print("H3:", text)
    low = text.lower()
    assert not _has_devanagari(text)
    assert "flight" in low and "ticket" in low and "please" in low


@_need("mix.wav")
def test_real_hinglish_events_consistent():
    text, events = _stream("mix.wav", "hinglish")
    finals = [e["text"] for e in events if e["type"] == "final"]
    assert finals and all(e.get("language") == "hinglish" for e in events if e["type"] in ("partial", "final") and e["text"])
    assert [e["segment_id"] for e in events if e["type"] == "final"] == list(range(len(finals)))
    assert len(set(finals)) == len(finals)  # no duplicated chunk


# ---------------------------------------------------------------------------
# Fast tests with a fake transcriber (no model needed)
# ---------------------------------------------------------------------------
from app import transcription_service as ts  # noqa: E402
from app.transcription_service import DecodeResult, Segment, Transcriber, is_garbage  # noqa: E402


class FakeT:
    def __init__(self, results, lid=None):
        self.results = list(results)
        self.calls = []
        self.lid = lid or {"en": 0.97, "hi": 0.02}

    def detect(self, audio, model=None):
        return dict(self.lid)

    def words(self, audio, language, prompt=None, model=None):
        return []                                       # no refinement in fake runs

    def transcribe(self, audio, language="auto", prompt=None, model=None):
        self.calls.append((language, prompt))
        r = self.results.pop(0) if self.results else self.results_last
        self.results_last = r
        return r


def _speech(sec):  # loud noise burst => passes the energy gate
    return (np.random.RandomState(0).randn(int(16000 * sec)) * 0.1).astype(np.float32)


def _sess(monkeypatch, results, language="auto"):
    fake = FakeT(results)
    monkeypatch.setattr(ts, "get_transcriber", lambda: fake)
    return StreamingSession(language), fake


def _res(*texts, lang="en"):
    return DecodeResult([Segment(i, i + 1, t) for i, t in enumerate(texts)], lang, 0.99)


def test_empty_segments_emit_nothing_and_no_crash(monkeypatch):
    s, _ = _sess(monkeypatch, [DecodeResult([], "en", 0.9)])
    s.append(_speech(1.5))
    assert s.step() == []
    assert s.step(force_final=True) == []


def test_silence_never_calls_whisper(monkeypatch):
    s, fake = _sess(monkeypatch, [_res("hallucinated")])
    s.append(np.zeros(16000 * 3, dtype=np.float32))
    assert s.step() == [] and fake.calls == []


def test_partial_then_final_and_buffer_consumed(monkeypatch):
    s, _ = _sess(monkeypatch, [_res("hello wor"), _res("hello world"), _res("hello world")])
    s.append(_speech(1.5))
    ev = s.step()
    assert len(ev) == 1 and ev[0]["type"] == "partial" and ev[0]["text"] == "hello wor" and ev[0]["segment_id"] == 0
    s.append(_speech(0.5))
    assert s.step()[0]["text"] == "hello world"
    s.append(np.zeros(16000, dtype=np.float32))  # >0.8 s trailing silence => final
    ev = [e for e in s.step() if e["type"] != "languages"]
    assert [e["type"] for e in ev] == ["final"] and ev[0]["text"] == "hello world"
    assert len(s.buffer) == 0 and s.committed == "hello world"


def test_duplicate_chunk_not_repeated(monkeypatch):
    s, _ = _sess(monkeypatch, [_res("how are you"), _res("how are you today")])
    s.append(_speech(1)); s.append(np.zeros(16000, dtype=np.float32))
    f1 = [e for e in s.step() if e["type"] == "final"]
    s.append(_speech(1)); s.append(np.zeros(16000, dtype=np.float32))
    f2 = [e for e in s.step() if e["type"] == "final"]
    assert f1[0]["text"] == "how are you" and f2[0]["text"] == "today"


def test_identical_partial_not_resent(monkeypatch):
    s, _ = _sess(monkeypatch, [_res("same text")])
    s.append(_speech(1.5))
    assert len(s.step()) == 1
    s.append(_speech(0.2))
    assert s.step() == []


def test_long_buffer_force_finalizes_stable_segments(monkeypatch):
    s, _ = _sess(monkeypatch, [DecodeResult([Segment(0, 6, "first part"), Segment(14, 16, "second par")], "en", 0.9)])
    s.append(_speech(16))
    ev = [e for e in s.step() if e["type"] != "languages"]
    assert [e["type"] for e in ev] == ["final", "partial"]
    assert ev[0]["text"] == "first part" and ev[1]["text"] == "second par"
    assert len(s.buffer) < 16000 * 3  # only the unfinished tail is kept


def test_hinglish_language_label_and_prompt_context(monkeypatch):
    s, fake = _sess(monkeypatch, [_res("aaj meeting hai", lang="en"), _res("aaj meeting hai kal", lang="en")], "hinglish")
    s.append(_speech(1.5)); ev = s.step()
    assert ev[0]["language"] == "hinglish"
    assert fake.calls[0] == ("hinglish", None)  # hinglish never runs LID


def _fake_model(captured):
    class M:
        def transcribe(self, audio, **kw):
            captured.update(kw)
            class I: language = kw.get("language") or "en"; language_probability = 1.0
            return iter([]), I()
    return M()


@pytest.mark.parametrize("mode,expected", [("hinglish", "en"), ("hi", "hi"), ("en", "en"), ("auto", None)])
def test_language_token_per_mode(mode, expected):
    """Hinglish must NOT force the Hindi decoder (root cause of empty/garbled output)."""
    cap = {}
    t = Transcriber(); t._model = _fake_model(cap); t._name = "x"
    t.transcribe(np.zeros(16000, dtype=np.float32), mode, "ctx text")
    assert cap["language"] == expected
    if mode == "hinglish":
        assert cap["initial_prompt"].endswith("ctx text") and ts.HINGLISH_PROMPT in cap["initial_prompt"]
    else:
        assert ts.HINGLISH_PROMPT not in (cap["initial_prompt"] or "")


def _lid(probs):
    return {c: probs.get(c, 0.0) for c in ("en", "hi", "kn", "ta", "mr", "ur")}


def _utterance(s, fake, text, lid, lang="en"):
    """Feed one 2 s utterance + silence and return the events of the final step."""
    fake.lid = lid; fake.results = [_res(text, lang=lang)]
    s.append(_speech(2)); s.append(np.zeros(16000, dtype=np.float32))
    return s.step()


def test_auto_language_events_and_summary(monkeypatch):
    s, fake = _sess(monkeypatch, [])
    ev = _utterance(s, fake, "namaskara", _lid({"kn": 0.93, "hi": 0.05}))
    fin = [e for e in ev if e["type"] == "final"][0]
    assert fin["language"] == "kn" and fin["language_info"]["uncertain"] is False
    assert fake.calls[-1][0] == "kn"            # decode used the detected language, not 'auto'
    summ = [e for e in ev if e["type"] == "languages"][0]
    assert [l["language"] for l in summ["languages"]] == ["kn"] and summ["mixed"] is False


def test_language_switch_kn_en_kn_is_ordered_and_mixed(monkeypatch):
    s, fake = _sess(monkeypatch, [])
    _utterance(s, fake, "ನಾಳೆ ಸಭೆ ಇದೆ", _lid({"kn": 0.95}))
    _utterance(s, fake, "I have a meeting", _lid({"en": 0.97}))
    ev = _utterance(s, fake, "ದಯವಿಟ್ಟು ಕಳುಹಿಸಿ", _lid({"kn": 0.94}))
    seq = [h["language"] for h in s.tracker.history]
    assert seq == ["kn", "en", "kn"]
    summ = s.summary()
    assert [l["language"] for l in summ["languages"]] == ["kn", "en"] and summ["mixed"] and summ["switches"] == 2
    assert [e["language"] for e in ev if e["type"] == "final"] == ["kn"]


def test_weak_flip_is_smoothed_but_strong_switch_accepted(monkeypatch):
    s, fake = _sess(monkeypatch, [])
    _utterance(s, fake, "one", _lid({"kn": 0.95}))
    ev = _utterance(s, fake, "two", _lid({"ta": 0.58, "kn": 0.38}))      # weak evidence of Tamil
    assert [e for e in ev if e["type"] == "final"][0]["language"] == "kn"
    ev = _utterance(s, fake, "three", _lid({"ta": 0.92, "kn": 0.05}))    # strong -> real switch
    assert [e for e in ev if e["type"] == "final"][0]["language"] == "ta"


def test_uncertain_never_invents_language(monkeypatch):
    s, fake = _sess(monkeypatch, [])
    ev = _utterance(s, fake, "mumble", _lid({"hi": 0.34, "mr": 0.33, "ur": 0.30}))
    fin = [e for e in ev if e["type"] == "final"][0]
    assert fin["language_info"]["uncertain"] is True
    summ = s.summary()
    assert summ["languages"] == [] and summ["uncertain"] is True and summ["mixed"] is False


def test_unsupported_language_mass_is_uncertain(monkeypatch):
    s, fake = _sess(monkeypatch, [])
    ev = _utterance(s, fake, "bonjour", {"fr": 0.9, "en": 0.04, "hi": 0.01})
    assert [e for e in ev if e["type"] == "final"][0]["language_info"]["uncertain"] is True


def test_short_speech_does_not_run_lid(monkeypatch):
    s, fake = _sess(monkeypatch, [_res("ok")])
    calls = []
    fake.detect = lambda a, model=None: calls.append(1) or {"en": 0.9}
    s.append(_speech(0.6)); s.step()
    assert calls == []                                # < 1 s of speech: no language ID


def test_verified_english_words_report_mixed_language(monkeypatch):
    s, fake = _sess(monkeypatch, [])
    monkeypatch.setattr(s, "_refined", lambda *a, **k: ("ನಾಳೆ ನನ್ನ meeting ಇದೆ", 1))   # English decode verified one word
    _utterance(s, fake, "ನಾಳೆ ನನ್ನ ಮೀಟಿಂಗ್ ಇದೆ", _lid({"kn": 0.95}), lang="kn")
    summ = s.summary()
    assert [l["language"] for l in summ["languages"]] == ["kn", "en"] and summ["languages"][1]["source"] == "text"
    assert summ["mixed"] is True


def test_unverified_latin_text_is_not_called_english(monkeypatch):
    s, fake = _sess(monkeypatch, [])
    _utterance(s, fake, "kaale maare office bethak", _lid({"ta": 0.9}), lang="ta")   # romanised garbage, no verification
    summ = s.summary()
    assert [l["language"] for l in summ["languages"]] == ["ta"] and summ["mixed"] is False


def test_manual_language_never_runs_lid(monkeypatch):
    s, fake = _sess(monkeypatch, [_res("hello")], "kn")
    fake.detect = lambda *a, **k: (_ for _ in ()).throw(AssertionError("LID must not run in manual mode"))
    s.append(_speech(2)); s.append(np.zeros(16000, dtype=np.float32))
    ev = s.step()
    assert fake.calls[0][0] == "kn" and [e for e in ev if e["type"] == "final"][0]["language_info"]["source"] == "selected"


def test_filters():
    assert is_garbage("ॐ " * 30, -0.1)
    assert is_garbage("प्रज्वाज्वाज्वाज्वाज्वाज्वाज्वाज्वाज्वाज्वाज्वाज्वाज्वा", -0.2)
    assert is_garbage("low confidence text", -1.5)
    assert not is_garbage("Please complete the project and send me the final report.", -0.2)
    assert ts._is_prompt_echo(ts.HINGLISH_PROMPT)
    assert not ts._is_prompt_echo("Aaj mujhe apne college project ki presentation complete karni hai")


def test_auto_waits_for_enough_speech_before_decoding(monkeypatch):
    s, fake = _sess(monkeypatch, [_res("hello")])
    s.append(_speech(0.6)); s.append(np.zeros(8000, dtype=np.float32))
    assert s.step() == [] and fake.calls == []        # < 1 s speech: neither LID nor decode ran
    s.append(_speech(1.5))
    assert s.step() and fake.calls                    # enough speech now


def test_context_prompt_rules(monkeypatch):
    s, fake = _sess(monkeypatch, [])
    _utterance(s, fake, "I have a meeting", _lid({"en": 0.97}))
    _utterance(s, fake, "ನಾಳೆ ಸಭೆ ಇದೆ", _lid({"kn": 0.95}), lang="kn")
    assert fake.calls[-1] == ("kn", None)             # English context must not prime Kannada decoding
    _utterance(s, fake, "ದಯವಿಟ್ಟು ಕಳುಹಿಸಿ", _lid({"kn": 0.95}), lang="kn")
    assert fake.calls[-1] == ("kn", None)             # token-hungry script: no context (keeps output budget)
    _utterance(s, fake, "please send it", _lid({"en": 0.97}))
    assert fake.calls[-1] == ("en", None)             # language changed back: still no stale context
    _utterance(s, fake, "thank you", _lid({"en": 0.97}))
    assert fake.calls[-1][1] == "please send it"      # same Latin-script language: context kept


def test_token_budget_fits_whisper_context():
    from app.transcription_service import max_new_tokens_for, estimate_tokens
    assert max_new_tokens_for(None) == 440
    assert max_new_tokens_for("hello world") + estimate_tokens("hello world") + 8 <= 448
    long_kn = "ನಾಳೆ ನನಗೆ ಕಚೇರಿಯಲ್ಲಿ ಸಭೆ ಇದೆ " * 10
    assert estimate_tokens(long_kn) <= 223 and max_new_tokens_for(long_kn) + estimate_tokens(long_kn) + 8 <= 448
    assert max_new_tokens_for(long_kn) >= 64
