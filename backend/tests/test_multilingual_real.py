"""Real Faster-Whisper pipeline tests on SYNTHETIC speech (edge-tts neural voices).

These measure the system, not real-world accuracy: synthetic speech is cleaner and more regular than
human speech and was produced by a non-native author's reference text. Per-language results are tracked
separately in eval/results/pipeline.json (python eval/run_pipeline_eval.py). Known limitations are
encoded as xfail so they stay visible instead of being hidden.
"""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "eval"))
from corpus import MIXED, PLAIN  # noqa: E402
from run_eval import cer  # noqa: E402
from run_pipeline_eval import stream  # noqa: E402

LANG_DIR = Path(__file__).parent / "samples" / "lang"
pytestmark = pytest.mark.skipif(not (LANG_DIR / "kn_plain.wav").exists(), reason="run eval/gen_samples.py first")


def script_ok(text: str, lang: str) -> bool:
    """Most letters of `text` are in the script of `lang` (guards against English text over native speech)."""
    from app.languages import BY_CODE
    from app.langid_service import script_of
    sc = [script_of(c) for c in text if c.isalpha()]
    return bool(sc) and sum(x == BY_CODE[lang].script for x in sc) / len(sc) >= 0.6


def langs_of(r):
    return [l["language"] for l in r["summary"]["languages"]]


# Telugu bound is looser: refinement writes the loanword office/ఆఫీసు in Latin, which counts as an error against the all-Telugu reference.
# (language, max CER on synthetic speech) - languages where auto-detect + routing is verified
VERIFIED = [("en", 0.05), ("hi", 0.40), ("kn", 0.25), ("ta", 0.10), ("te", 0.35), ("bn", 0.30), ("ne", 0.25), ("ur", 0.35)]


@pytest.mark.parametrize("lang,max_cer", VERIFIED)
def test_auto_detects_and_transcribes_single_language(lang, max_cer):
    r = stream(f"{lang}_plain")
    assert lang in langs_of(r), f"detected {langs_of(r)}"
    assert cer(PLAIN[lang], r["text"]) <= max_cer, r["text"]
    assert r["summary"]["uncertain"] is False


@pytest.mark.parametrize("lang", ["hi", "te", "mr"])
def test_mixed_with_english_keeps_latin_words_and_reports_mixed(lang):
    r = stream(f"{lang}_mixed")
    low = r["text"].lower()
    assert sum(w in low for w in ("meeting", "project", "report")) >= 2, r["text"]
    assert "en" in langs_of(r) and r["summary"]["mixed"] is True
    assert cer(MIXED[lang], r["text"]) <= 0.35


def test_no_translation_of_native_words():
    """Dual decoding must never replace native words by their English translation."""
    r = stream("hi_mixed")
    for translated in ("today", "my ", "is my"):
        assert translated not in r["text"].lower()


@pytest.mark.parametrize("name,expected", [("switch_kn_en_kn", ["kn", "en", "kn"]), ("switch_hi_en_hi", ["hi", "en", "hi"]),
                                           ("switch_ta_te", ["ta", "te"])])
def test_language_change_during_one_recording(name, expected):
    r = stream(name)
    assert [l for l, unc in r["seq"] if not unc] == expected, r["seq"]          # order preserved, no flicker
    assert r["summary"]["mixed"] is True and r["summary"]["switches"] == len(expected) - 1
    ids = [f["segment_id"] for f in r["finals"]]
    assert ids == list(range(len(ids)))                                          # consecutive, ordered
    assert [f["language"] for f in r["finals"]] == expected                      # per-segment labels in order
    for f, lang in zip(r["finals"], expected):                                   # text really is in that language's script
        assert script_ok(f["text"], lang), (lang, f["text"])


def test_uncertain_detection_is_reported_not_invented():
    """Kannada with English words confuses language ID (large-v3: en 0.24, spread over unsupported languages)."""
    r = stream("kn_mixed")
    assert r["summary"]["uncertain"] is True and langs_of(r) == []


def test_silence_produces_no_text_and_no_language():
    from app.transcription_service import StreamingSession
    s = StreamingSession("auto", "auto"); ev = []
    for i in range(0, 16000 * 8, 1600):
        s.append(np.zeros(1600, dtype=np.float32))
        if s.ready(): ev += s.step()
    ev += s.step(True)
    assert [e for e in ev if e["type"] == "final"] == [] and s.summary()["languages"] == []


def test_background_noise_makes_no_confident_language_claim():
    from app.transcription_service import StreamingSession
    rng = np.random.RandomState(1)
    s = StreamingSession("auto", "auto"); ev = []
    for i in range(0, 16000 * 8, 1600):
        s.append((rng.randn(1600) * 0.03).astype(np.float32))
        if s.ready(): ev += s.step()
    ev += s.step(True)
    finals = [e for e in ev if e["type"] == "final"]
    assert not finals or all(f["language_info"]["uncertain"] for f in finals), [f["text"] for f in finals]


def test_long_recording_is_bounded_ordered_and_not_duplicated():
    import wave
    parts = []
    for n in ("en_plain", "kn_plain", "hi_plain", "ta_plain", "en_plain", "te_plain", "kn_plain", "hi_plain", "en_plain", "ne_plain"):
        with wave.open(str(LANG_DIR / f"{n}.wav")) as w:
            parts += [np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768, np.zeros(16000, dtype=np.float32)]
    audio = np.concatenate(parts)
    assert len(audio) / 16000 > 60
    from app.transcription_service import StreamingSession
    s = StreamingSession("auto", "auto"); ev = []; peak = 0
    for i in range(0, len(audio), 1600):
        s.append(audio[i:i + 1600]); peak = max(peak, len(s.buffer))
        if s.ready(): ev += s.step()
    ev += s.step(True)
    finals = [e for e in ev if e["type"] == "final"]
    assert len(finals) >= 8 and [f["segment_id"] for f in finals] == list(range(len(finals)))
    assert peak / 16000 < 20                                   # rolling buffer stays bounded
    assert all(x["text"] != y["text"] for x, y in zip(finals, finals[1:]))   # no duplicated chunk (clips repeat, but never back-to-back)
    for f in finals:
        if f["language"] and not f["language_info"]["uncertain"] and f["language"] in ("kn", "hi", "ta", "te", "ne"):
            assert script_ok(f["text"], f["language"]), (f["language"], f["text"])
    assert {"en", "kn", "hi", "ta"} <= set(langs_of({"summary": s.summary()}))


# ---- known limitations of the current models (documented, visible) ----------------------
@pytest.mark.xfail(reason="Whisper language ID confuses Marathi with Hindi (measured)", strict=False)
def test_marathi_auto_detect():
    assert "mr" in langs_of(stream("mr_plain"))


@pytest.mark.xfail(reason="Whisper language ID confuses Gujarati with Hindi and decoding is weak (measured)", strict=False)
def test_gujarati_auto_detect_and_accuracy():
    r = stream("gu_plain")
    assert "gu" in langs_of(r) and cer(PLAIN["gu"], r["text"]) <= 0.45


@pytest.mark.xfail(reason="Malayalam is not usable with any installed Whisper model (CER ~1.0)", strict=False)
def test_malayalam_accuracy():
    assert cer(PLAIN["ml"], stream("ml_plain")["text"]) <= 0.45


@pytest.mark.xfail(reason="Hindi/Urdu are acoustically near-identical; Urdu mixed speech is labelled Hindi", strict=False)
def test_urdu_mixed_language_id():
    assert "ur" in langs_of(stream("ur_mixed"))
