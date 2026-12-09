"""Per-language synthetic accuracy report for the installed Whisper model.
Usage: python eval/run_eval.py [model=small] -> eval/results/<model>.json + printed table.
Synthetic TTS audio only: NOT a substitute for native-speaker microphone testing."""
import json, re, sys, time, wave
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent)); sys.path.insert(0, str(Path(__file__).parent.parent))
from corpus import CS_PROMPT, EN_WORDS, MIXED, PLAIN
from app.transcription_service import get_transcriber, max_new_tokens_for

SAMPLES = Path(__file__).parent.parent / "tests" / "samples" / "lang"

def wav(n):
    with wave.open(str(SAMPLES / f"{n}.wav")) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768

def norm(s): return re.sub(r"[\W_]+", "", s.lower())
def cer(ref, hyp):
    r, h = norm(ref), norm(hyp)
    if not r: return 0.0
    prev = list(range(len(h) + 1))
    for i, a in enumerate(r, 1):
        cur = [i]
        for j, b in enumerate(h, 1): cur.append(min(prev[j] + 1, cur[j-1] + 1, prev[j-1] + (a != b)))
        prev = cur
    return prev[-1] / len(r)

def main(model_name="small"):
    t = get_transcriber(); t.load(model_name); m = t._model; print("device", t.device)
    def run(a, lang, prompt=None):
        segs, info = m.transcribe(a, language=lang, beam_size=1, initial_prompt=prompt, vad_filter=True,
                                  condition_on_previous_text=False, temperature=0.0, max_new_tokens=max_new_tokens_for(prompt))
        return " ".join(s.text.strip() for s in segs), info
    rows = {}
    for lang in PLAIN:
        a = wav(f"{lang}_plain"); t0 = time.time()
        det = m.detect_language(a)[:2]; hyp, _ = run(a, lang)
        row = {"lid_plain": det[0], "lid_ok": det[0] == lang, "lid_prob": round(det[1], 2), "cer_plain": round(cer(PLAIN[lang], hyp), 2), "hyp_plain": hyp,
               "rtf": round((time.time() - t0) / (len(a) / 16000), 2)}
        if lang in MIXED:
            a = wav(f"{lang}_mixed")
            for key, prompt in (("noprompt", None), ("csprompt", CS_PROMPT[lang])):
                hyp, _ = run(a, lang, prompt)
                row[f"mixed_{key}"] = {"cer": round(cer(MIXED[lang], hyp), 2),
                    "en_words_latin": sum(w in hyp.lower() for w in EN_WORDS), "hyp": hyp}
            row["lid_mixed"] = m.detect_language(a)[0]
        rows[lang] = row
        print(lang, {k: v for k, v in row.items() if not k.startswith("hyp")})
    out = Path(__file__).parent / "results"; out.mkdir(exist_ok=True)
    (out / f"{model_name}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    cap = {l: {"cer_plain": v["cer_plain"], "lid_ok": v["lid_ok"], "lid": v["lid_plain"], "lid_prob": v["lid_prob"], "rtf": v["rtf"],
               "cer_mixed": v.get("mixed_noprompt", {}).get("cer")} for l, v in rows.items()}
    (Path(__file__).parent.parent / "app" / "capabilities" / f"{model_name}.json").write_text(json.dumps(cap, indent=1), encoding="utf-8")

if __name__ == "__main__":
    main(*sys.argv[1:])
