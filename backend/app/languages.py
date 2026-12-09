"""Language registry + honest capability reporting.

A language is only called "verified" when a measurement says so. Capability data lives in
app/capabilities/<model>.json, produced by `python eval/run_eval.py <model>` (synthetic TTS
audio - never native-speaker validated, hence `native_validated` is always False here).

Tiers (per model):
  verified     plain-speech CER <= 0.25 on synthetic audio (still needs native testing)
  limited      CER 0.25-0.60: partially usable, expect many errors
  poor         CER > 0.60: output is mostly wrong with this model
  unvalidated  model has the language token but we have no measurement (no synthetic voice)
  unsupported  no installed model has this language
"""
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional

CAP_DIR = Path(__file__).parent / "capabilities"
VERIFIED_CER, LIMITED_CER = 0.25, 0.60


@dataclass(frozen=True)
class Language:
    code: str
    name: str
    native: str
    script: str
    whisper: bool          # Whisper (multilingual) has a language token for it
    scheduled: bool = True  # in the Eighth Schedule (or English)


LANGUAGES: List[Language] = [
    Language("en", "English", "English", "Latin", True),
    Language("hi", "Hindi", "हिन्दी", "Devanagari", True),
    Language("kn", "Kannada", "ಕನ್ನಡ", "Kannada", True),
    Language("ta", "Tamil", "தமிழ்", "Tamil", True),
    Language("te", "Telugu", "తెలుగు", "Telugu", True),
    Language("bn", "Bengali", "বাংলা", "Bengali", True),
    Language("mr", "Marathi", "मराठी", "Devanagari", True),
    Language("ml", "Malayalam", "മലയാളം", "Malayalam", True),
    Language("gu", "Gujarati", "ગુજરાતી", "Gujarati", True),
    Language("pa", "Punjabi", "ਪੰਜਾਬੀ", "Gurmukhi", True),
    Language("as", "Assamese", "অসমীয়া", "Bengali", True),
    Language("ne", "Nepali", "नेपाली", "Devanagari", True),
    Language("ur", "Urdu", "اردو", "Arabic", True),
    Language("sa", "Sanskrit", "संस्कृतम्", "Devanagari", True),
    Language("sd", "Sindhi", "سنڌي", "Arabic", True),
    # Eighth Schedule languages with NO Whisper token (need a different ASR model, see docs)
    Language("or", "Odia", "ଓଡ଼ିଆ", "Odia", False),
    Language("ks", "Kashmiri", "كٲشُر", "Arabic", False),
    Language("kok", "Konkani", "कोंकणी", "Devanagari", False),
    Language("mai", "Maithili", "मैथिली", "Devanagari", False),
    Language("mni", "Manipuri (Meitei)", "ꯃꯦꯇꯦꯏ", "Meitei Mayek", False),
    Language("sat", "Santali", "ᱥᱟᱱᱛᱟᱲᱤ", "Ol Chiki", False),
    Language("brx", "Bodo", "बड़ो", "Devanagari", False),
    Language("doi", "Dogri", "डोगरी", "Devanagari", False),
]
# Commonly spoken, not in the Eighth Schedule. Research list only - not selectable.
FUTURE_LANGUAGES = [
    ("bho", "Bhojpuri"), ("tcy", "Tulu"), ("raj", "Rajasthani"), ("hne", "Chhattisgarhi"),
    ("kha", "Khasi"), ("awa", "Awadhi"), ("mag", "Magahi"), ("lus", "Mizo"), ("grt", "Garo"),
]
BY_CODE: Dict[str, Language] = {l.code: l for l in LANGUAGES}
WHISPER_CODES = [l.code for l in LANGUAGES if l.whisper]
SPECIAL_MODES = {"auto", "hinglish"}


def is_valid_mode(mode: str) -> bool:
    return mode in SPECIAL_MODES or (mode in BY_CODE and BY_CODE[mode].whisper)


@lru_cache
def _capabilities(model: str) -> Optional[dict]:
    p = CAP_DIR / f"{model}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def available_models() -> List[str]:
    return sorted(p.stem for p in CAP_DIR.glob("*.json"))


def tier_for(lang: Language, model: str) -> dict:
    if not lang.whisper:
        return {"tier": "unsupported", "cer": None, "lid_ok": None}
    cap = (_capabilities(model) or {}).get(lang.code)
    if not cap:
        return {"tier": "unvalidated", "cer": None, "lid_ok": None}
    cer = cap["cer_plain"]
    tier = "verified" if cer <= VERIFIED_CER else "limited" if cer <= LIMITED_CER else "poor"
    return {"tier": tier, "cer": cer, "lid_ok": cap.get("lid_ok")}


def best_model_for(code: str, candidates: List[str]) -> Optional[str]:
    """Measured-best model for a language among `candidates` (lowest plain CER)."""
    scored = [(c, (_capabilities(c) or {}).get(code, {}).get("cer_plain")) for c in candidates]
    scored = [(c, v) for c, v in scored if v is not None]
    return min(scored, key=lambda x: x[1])[0] if scored else None


CER_SLACK = 0.10   # accept a faster model if it is within this CER of the most accurate one


def auto_routes(models: List[str]) -> Dict[str, str]:
    """Per-language model choice from measurements: the fastest model whose plain-speech CER is
    within CER_SLACK of the best measured CER for that language (accuracy first, then speed)."""
    routes: Dict[str, str] = {}
    for l in LANGUAGES:
        rows = [(m, (_capabilities(m) or {}).get(l.code)) for m in models]
        rows = [(m, c) for m, c in rows if c]
        if not rows:
            continue
        best = min(c["cer_plain"] for _, c in rows)
        ok = [(c.get("rtf", 9), m) for m, c in rows if c["cer_plain"] <= best + CER_SLACK]
        routes[l.code] = min(ok)[1]
    return routes


def describe(model: str, route_models: Optional[List[str]] = None, lid_model: str = "large-v3") -> dict:
    """model == "auto": each language is judged on the model the router would use for it,
    auto-detect reliability on `lid_model` (the model that does language ID)."""
    routes = auto_routes(route_models or ["small", "large-v3"]) if model == "auto" else {}
    out = []
    for l in LANGUAGES:
        used = routes.get(l.code, route_models[0] if route_models else "small") if model == "auto" else model
        t = tier_for(l, used)
        lid = (_capabilities(lid_model if model == "auto" else model) or {}).get(l.code, {}).get("lid_ok") if l.whisper else None
        lidcap = (_capabilities(lid_model if model == "auto" else model) or {}).get(l.code, {}) if l.whisper else {}
        confused = lidcap.get("lid") if lidcap and lidcap.get("lid_ok") is False else None
        out.append({
            "auto_detect_confused_as": confused,
            "code": l.code, "name": l.name, "native": l.native, "script": l.script,
            "selectable": l.whisper, "tier": t["tier"], "synthetic_cer": t["cer"], "model_used": used if l.whisper else None,
            "auto_detect_reliable": lid, "native_validated": False,
        })
    return {
        "model": model, "measured": model == "auto" or _capabilities(model) is not None,
        "modes": [{"code": "auto", "name": "Auto-detect"}, {"code": "hinglish", "name": "Hinglish (Roman script)"}],
        "languages": out,
        "future": [{"code": c, "name": n} for c, n in FUTURE_LANGUAGES],
    }
