"""Segment-level language identification with smoothing, and mixed-language reporting.

Design rules (see docs/MULTILINGUAL.md):
  * LID only runs on speech with >= MIN_SPEECH seconds of context (never on 100 ms frames).
  * Probabilities are restricted to the supported language set and averaged over all
    observations inside one utterance (a growing buffer is observed repeatedly).
  * A language change versus the previous utterance needs confidence >= SWITCH_CONF, otherwise the
    previous language is kept when the model still gives it >= HOLD_PROB (anti-flicker).
  * Results below CONF / MARGIN, or with too little probability mass on supported languages,
    are reported as `uncertain` - a language is never invented.
"""
import re
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Dict, List, Optional

MIN_SPEECH = 1.0       # seconds of speech needed before LID is trusted at all
CONF = 0.55            # min top-1 probability
MARGIN = 0.15          # min gap between top-1 and top-2
SWITCH_CONF = 0.70     # confidence needed to change language vs previous utterance
HOLD_PROB = 0.20       # previous language is kept if it still has this much probability
MIN_PRESENT_SECONDS = 1.0  # a language needs this much confident speech to be reported as present
MIN_MASS = 0.5         # probability mass the model must put on supported languages

_SCRIPT_RANGES = {
    "Latin": [(0x41, 0x5A), (0x61, 0x7A), (0xC0, 0x24F)],
    "Devanagari": [(0x900, 0x97F)], "Bengali": [(0x980, 0x9FF)], "Gurmukhi": [(0xA00, 0xA7F)],
    "Gujarati": [(0xA80, 0xAFF)], "Odia": [(0xB00, 0xB7F)], "Tamil": [(0xB80, 0xBFF)],
    "Telugu": [(0xC00, 0xC7F)], "Kannada": [(0xC80, 0xCFF)], "Malayalam": [(0xD00, 0xD7F)],
    "Arabic": [(0x600, 0x6FF), (0x750, 0x77F), (0xFB50, 0xFDFF), (0xFE70, 0xFEFF)],
}


def script_of(ch: str) -> Optional[str]:
    o = ord(ch)
    for name, rngs in _SCRIPT_RANGES.items():
        if any(a <= o <= b for a, b in rngs):
            return name
    return None


def latin_word_count(text: str) -> int:
    """Number of Latin-script words (>=2 letters) - used as text evidence of English-like words."""
    return len([w for w in re.findall(r"[A-Za-zÀ-ɏ]{2,}", text)])


def restrict(raw: Dict[str, float], allowed: List[str]) -> tuple[Dict[str, float], float]:
    """Keep supported languages and renormalise. Returns (probs, mass_on_allowed)."""
    mass = sum(raw.get(c, 0.0) for c in allowed)
    if mass <= 0:
        return {}, 0.0
    return {c: raw.get(c, 0.0) / mass for c in allowed}, mass


@dataclass
class Decision:
    language: Optional[str]
    confidence: float
    uncertain: bool
    alternatives: List[dict] = field(default_factory=list)
    smoothed: bool = False
    reason: Optional[str] = None

    def as_dict(self) -> dict:
        return {"language": self.language, "confidence": round(self.confidence, 3), "uncertain": self.uncertain,
                "alternatives": self.alternatives, "smoothed": self.smoothed, "reason": self.reason}


class LanguageTracker:
    def __init__(self, allowed: List[str]) -> None:
        self.allowed = allowed
        self.history: List[dict] = []
        self.last_language: Optional[str] = None
        self._pending: Optional[str] = None
        self._reset()

    def _reset(self) -> None:
        self._acc: Dict[str, float] = {}
        self._w = 0.0
        self._mass = 0.0
        self.observations = 0

    # -- per-utterance evidence ---------------------------------------------------------
    def observe(self, raw_probs: Dict[str, float], speech_seconds: float) -> None:
        probs, mass = restrict(raw_probs, self.allowed)
        if not probs or speech_seconds < MIN_SPEECH:
            return
        w = max(speech_seconds, 0.1)
        for c, p in probs.items():
            self._acc[c] = self._acc.get(c, 0.0) + p * w
        self._mass += mass * w
        self._w += w
        self.observations += 1

    def current(self) -> Decision:
        if self._w == 0:
            return Decision(self.last_language, 0.0, True, reason="not enough speech yet")
        probs = {c: v / self._w for c, v in self._acc.items()}
        mass = self._mass / self._w
        ranked = sorted(probs.items(), key=lambda kv: -kv[1])
        (l1, p1), (l2, p2) = ranked[0], (ranked[1] if len(ranked) > 1 else (None, 0.0))
        alts = [{"language": c, "probability": round(p, 3)} for c, p in ranked[1:3] if p >= 0.05]
        if mass < MIN_MASS:
            return Decision(l1, p1, True, alts, reason="speech does not match a supported language")
        lang, smoothed = l1, False
        if self.last_language and l1 != self.last_language and p1 < SWITCH_CONF \
                and probs.get(self.last_language, 0.0) >= HOLD_PROB and self._pending != l1:
            lang, smoothed = self.last_language, True   # weak evidence of a switch: keep previous
        conf = probs.get(lang, 0.0)
        uncertain = conf < CONF or (not smoothed and (p1 - p2) < MARGIN)
        return Decision(lang, conf, uncertain, alts, smoothed,
                        "low confidence or close competitor" if uncertain else None)

    def commit(self, speech_seconds: float, text: str, english_words: int = 0) -> Decision:
        """Close the utterance, store it in order, and update smoothing state."""
        d = self.current()
        raw_top = max(self._acc, key=self._acc.get) if self._w else None
        if d.language and not d.uncertain:
            if raw_top != d.language:      # a blip was smoothed away; remember it as a possible switch
                self._pending = raw_top
            else:
                self._pending = None
            self.last_language = d.language
        elif raw_top and raw_top != self.last_language:
            self._pending = raw_top
        self.history.append({"index": len(self.history), "language": d.language, "confidence": round(d.confidence, 3),
                             "uncertain": d.uncertain, "smoothed": d.smoothed, "speech_seconds": round(speech_seconds, 2),
                             "english_words": english_words, "text_len": len(text)})
        self._reset()
        return d

    # -- recording-level report ---------------------------------------------------------
    def summary(self, script_of_lang: Dict[str, str]) -> dict:
        present: "OrderedDict[str, dict]" = OrderedDict()
        for h in self.history:
            if h["language"] and not h["uncertain"]:
                e = present.setdefault(h["language"], {"language": h["language"], "seconds": 0.0, "segments": 0, "source": "audio"})
                e["seconds"] = round(e["seconds"] + h["speech_seconds"], 2)
                e["segments"] += 1
        langs = OrderedDict((k, v) for k, v in present.items() if v["seconds"] >= MIN_PRESENT_SECONDS)
        # Text evidence: English words VERIFIED by an independent English decode (see codeswitch.py)
        # inside non-English speech. Arbitrary Latin-script output is NOT counted as English.
        eng = sum(h["english_words"] for h in self.history if h["language"] and h["language"] != "en")
        if eng >= 1 and "en" not in langs and any(l != "en" for l in langs):
            langs["en"] = {"language": "en", "seconds": None, "segments": 0, "source": "text", "english_words": eng}
        switches = 0
        seq = [h["language"] for h in self.history if h["language"] and not h["uncertain"]]
        for a, b in zip(seq, seq[1:]):
            switches += a != b
        has_speech = bool(self.history)
        uncertain = has_speech and (not langs or self.history[-1]["uncertain"])
        return {"languages": list(langs.values()), "mixed": len(langs) >= 2, "switches": switches,
                "uncertain": uncertain, "segments": len(self.history)}
