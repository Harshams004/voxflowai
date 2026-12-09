"""Measure intra-sentence code-switch refinement on synthetic audio.
Reports per language: English-word recall (mixed clips), CER before/after, and false insertions on plain clips."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent)); sys.path.insert(0, str(Path(__file__).parent.parent))
from corpus import EN_WORDS, MIXED, PLAIN
from run_eval import cer, wav
from app import languages as L
from app.codeswitch import join, refine
from app.transcription_service import get_transcriber

def main(model="small"):
    t = get_transcriber(); t.load(model); rows = {}
    for lang in MIXED:
        script = L.BY_CODE[lang].script; res = {}
        a = wav(f"{lang}_mixed"); nat = t.words(a, lang, None, model); en = t.words(a, "en", None, model)
        base = join(nat); words, n, conf = refine(nat, en, script); ref = join(words)
        rec = lambda h: sum(w in h.lower() for w in EN_WORDS)
        res.update(base_cer=round(cer(MIXED[lang], base), 2), refined_cer=round(cer(MIXED[lang], ref), 2),
                   en_words_base=rec(base), en_words_refined=rec(ref), replaced=n, refined=ref)
        p = wav(f"{lang}_plain"); pn = t.words(p, lang, None, model); pe = t.words(p, "en", None, model)
        pw, pr, _ = refine(pn, pe, script); res["plain_false_insertions"] = pr; res["plain_text_after"] = join(pw)
        rows[lang] = res
        print(lang, {k: v for k, v in res.items() if k not in ("refined", "plain_text_after")}, "\n    ", ref)
    Path(__file__).parent.joinpath("results", f"codeswitch_{model}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
main(*sys.argv[1:])
