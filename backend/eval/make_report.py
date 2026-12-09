"""Build docs/LANGUAGE_REPORT.md from measured results (no hand-typed numbers).
Usage: python eval/make_report.py"""
import json
from pathlib import Path

R = Path(__file__).parent / "results"; OUT = Path(__file__).parent.parent.parent / "docs" / "LANGUAGE_REPORT.md"
import sys; sys.path.insert(0, str(Path(__file__).parent.parent))
from app import languages as L

def load(n):
    p = R / f"{n}.json"; return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

small, large, pipe, cs = load("small"), load("large-v3"), load("pipeline"), load("codeswitch_large-v3")
routes = L.auto_routes(["small", "large-v3"])
o = ["# Language report (generated)", "",
     "All figures are from **synthetic text-to-speech audio** (edge-tts neural voices) with reference sentences written by a non-native author. "
     "CER = character error rate on plain single-language speech (lower is better; >1 means mostly wrong). "
     "**No language has been validated with native speakers.** Regenerate with `python eval/make_report.py`.", "",
     "## 1. Whisper model comparison per language (decode of the clean clip, language forced)", "",
     "| Language | small CER | small LID | large-v3 CER | large-v3 LID | router picks | tier (router model) |", "|---|---|---|---|---|---|---|"]
for l in L.LANGUAGES:
    if not l.whisper:
        o.append(f"| {l.name} ({l.code}) | - | - | - | - | - | **unsupported** (no Whisper token) |"); continue
    s, g = small.get(l.code), large.get(l.code)
    fmt = lambda c: (f"{c['cer_plain']}", "ok" if c["lid_ok"] else f"->{c.get('lid') or c.get('lid_plain')}") if c else ("n/a", "n/a")
    sc, sl = fmt(s); gc, gl = fmt(g); m = routes.get(l.code, "-")
    o.append(f"| {l.name} ({l.code}) | {sc} | {sl} | {gc} | {gl} | {m} | {L.tier_for(l, m)['tier'] if m != '-' else 'unvalidated (no synthetic voice)'} |")
o += ["", "LID column: `ok` = Whisper language ID picked the right language on the clean clip; `->xx` = it picked `xx` instead.", "",
      "## 2. End-to-end pipeline (Auto mode: language ID + routing + code-switch refinement + streaming)", "",
      "| Language | detected (plain) | uncertain | CER plain | detected (mixed w/ English) | mixed flag | CER mixed |", "|---|---|---|---|---|---|---|"]
for k, v in pipe.items():
    if k.startswith("switch"): continue
    o.append(f"| {k} | {'+'.join(v['detected']) or 'uncertain'} | {v['uncertain']} | {v['cer']} | {'+'.join(v.get('mixed_detected') or []) or ('uncertain' if 'mixed_detected' in v else '-')} | {v.get('mixed_flag', '-')} | {v.get('mixed_cer', '-')} |")
o += ["", "## 3. Language switching inside one recording", "", "| Recording | per-utterance language sequence | languages reported | mixed | switches |", "|---|---|---|---|---|"]
for k, v in pipe.items():
    if k.startswith("switch"):
        o.append(f"| {k} | {' -> '.join(('?' if u else str(l)) for l, u in v['seq'])} | {' + '.join(x['language'] for x in v['summary']['languages'])} | {v['summary']['mixed']} | {v['summary']['switches']} |")
o += ["", "## 4. Intra-sentence code-switch refinement (large-v3, English words kept in Latin script)", "",
      "| Language | CER before | CER after | English words recovered (of 4) | replaced |", "|---|---|---|---|---|"]
for k, v in cs.items():
    o.append(f"| {k} | {v['base_cer']} | {v['refined_cer']} | {v['en_words_base']} -> {v['en_words_refined']} | {v['replaced']} |")
OUT.write_text("\n".join(o) + "\n", encoding="utf-8"); print("wrote", OUT)
