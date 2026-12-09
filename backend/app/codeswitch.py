"""Intra-sentence code-switch refinement (native language + English words kept in Latin script).

Problem: Whisper's native-language decoder transliterates English loanwords into the native script
("meeting" -> "ಮೀಟಿಂಗ್"/"मीटिंग"). Forcing the English decoder on the same audio recovers the English
words with high probability, but also *translates* native words ("मेरी" -> "my").

Method (dual decode + phonetic consistency, never translation):
  1. decode the utterance with the native language (word timestamps)      -> N words
  2. decode the same audio with language="en" (word timestamps)           -> E words
  3. replace a native word by an English word ONLY IF
       * the English word is >= 3 letters, ASCII, and has probability >= MIN_PROB,
       * it is close in time to the native word, and
       * the romanised native word is phonetically consistent with the English word
         (consonant-skeleton edit distance ratio <= MAX_RATIO).
     A translation such as "my" for "मेरी" fails step 3, so it is never inserted.
Limits: agglutinative fusions (Tamil/Malayalam/Kannada suffixes glued to the English stem) are not
split; scripts without a phonetic romaniser here (Arabic/Urdu/Sindhi) are skipped.
"""
import re
from dataclasses import dataclass
from typing import List, Optional, Tuple

MIN_PROB = 0.70
MAX_RATIO = 0.34
TIME_SLACK = 0.45

try:
    from indic_transliteration import sanscript as _s

    _SCHEMES = {
        "Devanagari": _s.DEVANAGARI, "Kannada": _s.KANNADA, "Tamil": _s.TAMIL, "Telugu": _s.TELUGU,
        "Bengali": _s.BENGALI, "Malayalam": _s.MALAYALAM, "Gujarati": _s.GUJARATI, "Gurmukhi": _s.GURMUKHI,
    }
except Exception:  # noqa: BLE001  (optional dependency)
    _s, _SCHEMES = None, {}

_PUNCT = r"[\s.,;:!?।॥\"'()\[\]\-–—…]"
_CHILLU = {"ർ": "ര്", "ൽ": "ല്", "ൺ": "ണ്", "ൻ": "ന്", "ൾ": "ള്", "ൿ": "ക്"}
_FOLD = {**dict.fromkeys("pbf", "P"), **dict.fromkeys("td", "T"), **dict.fromkeys("kgc", "K"),
         **dict.fromkeys("szj", "S"), **dict.fromkeys("nm", "N"), "l": "L", "r": "R", **dict.fromkeys("vw", "V")}


@dataclass
class Word:
    text: str
    start: float
    end: float
    prob: float


def skeleton(roman: str) -> str:
    """Language-independent consonant skeleton (vowels dropped, voicing/aspiration/nasals folded)."""
    s = roman.lower()
    s = re.sub(r"c(?=[eiy])", "s", s)
    for a, b in (("ck", "k"), ("ph", "p"), ("sh", "s"), ("ch", "s"), ("th", "t"), ("dh", "t"), ("kh", "k"),
                 ("gh", "k"), ("bh", "p"), ("x", "ks"), ("q", "k")):
        s = s.replace(a, b)
    out = [_FOLD[c] for c in s if c in _FOLD]
    return "".join(c for i, c in enumerate(out) if i == 0 or c != out[i - 1])


def _lev(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def phonetic_ratio(native_word: str, english_word: str, script: str) -> float:
    """0 = identical skeleton, 1 = unrelated. 1.0 if the script cannot be romanised."""
    scheme = _SCHEMES.get(script)
    if not scheme or _s is None:
        return 1.0
    w = re.sub(_PUNCT, "", native_word)
    for k, v in _CHILLU.items():
        w = w.replace(k, v)
    a, b = skeleton(_s.transliterate(w, scheme, _s.ITRANS)), skeleton(english_word)
    if len(a) < 2 or len(b) < 2:
        return 1.0
    return _lev(a, b) / max(len(a), len(b))


def _is_native(text: str) -> bool:
    return bool(re.search(r"[^\x00-ɏ\s\W]", text)) and not re.fullmatch(r"[\x00-ɏ\s\W]*", text)


def refine(native: List[Word], english: List[Word], script: str) -> Tuple[List[Word], int, int]:
    """Return (words, replaced, confirmed). `confirmed` = Latin-script words already present in the native
    decode that the English decoder independently produced (>= 0.5 prob, close in time): verified English."""
    out = [Word(w.text, w.start, w.end, w.prob) for w in native]
    used: set = set()
    replaced = 0
    for e in english:
        clean = re.sub(r"[^A-Za-z]", "", e.text)
        if len(clean) < 3 or e.prob < MIN_PROB:
            continue
        best: Optional[Tuple[float, int]] = None
        for i, n in enumerate(out):
            if i in used or not _is_native(n.text):
                continue
            if n.end < e.start - TIME_SLACK or n.start > e.end + TIME_SLACK:
                continue
            r = phonetic_ratio(n.text, clean, script)
            if r <= MAX_RATIO and (best is None or r < best[0]):
                best = (r, i)
        if best:
            i = best[1]
            lead = re.match(r"^\s*", out[i].text).group(0)
            trail = re.search(_PUNCT + "*$", out[i].text).group(0)
            out[i] = Word(lead + clean.lower() + trail, out[i].start, out[i].end, e.prob)
            used.add(i)
            replaced += 1
    confirmed = 0
    for i, n in enumerate(out):
        w = re.sub(r"[^A-Za-z]", "", n.text)
        if i in used or len(w) < 3 or _is_native(n.text):
            continue
        if any(re.sub(r"[^A-Za-z]", "", e.text).lower() == w.lower() and e.prob >= 0.5
               and not (n.end < e.start - TIME_SLACK or n.start > e.end + TIME_SLACK) for e in english):
            confirmed += 1
    return out, replaced, confirmed


def join(words: List[Word]) -> str:
    return re.sub(r"\s+", " ", "".join(w.text if w.text[:1].isspace() or not i else " " + w.text for i, w in enumerate(words))).strip()
