"""End-to-end pipeline evaluation: stream each synthetic clip through StreamingSession in Auto mode
(language ID + routing + refinement) and report detected languages, text CER and mixed-language flags.
Usage: python eval/run_pipeline_eval.py -> eval/results/pipeline.json"""
import json, sys, time
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent)); sys.path.insert(0, str(Path(__file__).parent.parent))
from corpus import MIXED, PLAIN
from run_eval import cer, wav
from app.transcription_service import StreamingSession

def stream(name: str, mode: str = "auto", model: str = "auto", tail_silence: float = 2.0):
    a = np.concatenate([wav(name), np.zeros(int(16000 * tail_silence), dtype=np.float32)])
    s = StreamingSession(mode, model); events = []; t0 = time.time()
    for i in range(0, len(a), 1600):
        s.append(a[i:i + 1600])
        if s.ready(): events += s.step()
    events += s.step(force_final=True)
    finals = [e for e in events if e["type"] == "final"]
    return {"text": " ".join(e["text"] for e in finals), "finals": finals, "events": events, "summary": s.summary(),
            "seq": [(h["language"], h["uncertain"]) for h in s.tracker.history], "seconds": round(time.time() - t0, 1)}

def main():
    rows = {}
    for lang in PLAIN:
        r = stream(f"{lang}_plain"); d = {"expected": lang, "detected": [l["language"] for l in r["summary"]["languages"]],
            "uncertain": r["summary"]["uncertain"], "cer": round(cer(PLAIN[lang], r["text"]), 2), "text": r["text"]}
        if lang in MIXED:
            m = stream(f"{lang}_mixed"); d["mixed_detected"] = [l["language"] for l in m["summary"]["languages"]]
            d["mixed_flag"] = m["summary"]["mixed"]; d["mixed_text"] = m["text"]; d["mixed_cer"] = round(cer(MIXED[lang], m["text"]), 2)
        rows[lang] = d; print(lang, {k: v for k, v in d.items() if k not in ("text", "mixed_text")}, "\n   ", d["text"], "\n   ", d.get("mixed_text"))
    for name in ("switch_kn_en_kn", "switch_hi_en_hi", "switch_ta_te"):
        r = stream(name); rows[name] = {"seq": r["seq"], "summary": r["summary"], "text": r["text"]}
        print(name, r["seq"], r["summary"]["languages"], "mixed=", r["summary"]["mixed"], "switches=", r["summary"]["switches"])
    Path(__file__).parent.joinpath("results", "pipeline.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1, default=str), encoding="utf-8")

if __name__ == "__main__":
    main()
