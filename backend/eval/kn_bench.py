"""Kannada ASR benchmark: identical audio -> several models -> CER/WER + quality diagnostics.

Manifest (JSONL): {"id","audio","ref","tags":[...],"duration"}; build with `build_manifest_fleurs()` or your own
recordings (see eval/KANNADA_BENCHMARK.md). Models are adapters with .name and .transcribe(wav_float32)->str.
Usage:  python eval/kn_bench.py <manifest.jsonl> <model> [<model> ...] [--n 80]    model in {whisper-large-v3, whisper-small, indic-conformer}
NOTE: results are only as good as the recordings: FLEURS = real native read speech (not conversational, almost no code-switching)."""
import json, re, sys, time, unicodedata, zlib
from pathlib import Path
import numpy as np

HERE = Path(__file__).parent; sys.path.insert(0, str(HERE.parent))

# ---------- text normalisation + metrics ----------------------------------------------------
_PUNCT = re.compile(r"[\s\.,;:!?\"'()\[\]\-–—…।॥/\|_*#@%&+=<>{}~`^$0-9೦-೯]+")

def norm(s: str) -> str:
    """NFC, drop punctuation/digits/spaces. Kannada digits and numerals are excluded on both sides (formatting differs by model)."""
    return _PUNCT.sub("", unicodedata.normalize("NFC", s)).lower()

def lev(a, b) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1): cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]

def cer(ref: str, hyp: str) -> float:
    r, h = norm(ref), norm(hyp); return lev(r, h) / max(len(r), 1)

def wer(ref: str, hyp: str) -> float:
    tok = lambda s: [w for w in _PUNCT.sub(" ", unicodedata.normalize("NFC", s)).split() if w]
    r, h = tok(ref), tok(hyp); return lev(r, h) / max(len(r), 1)

def diagnostics(ref: str, hyp: str) -> dict:
    letters = [c for c in hyp if c.isalpha()]
    latin = sum(1 for c in letters if c.isascii())
    kn = sum(1 for c in letters if "ಀ" <= c <= "೿")
    toks = hyp.split()
    rep = bool(len(toks) >= 6 and len(set(toks)) / len(toks) < 0.4)
    raw = hyp.encode("utf-8"); comp = len(raw) / max(len(zlib.compress(raw)), 1) if len(raw) > 40 else 1.0
    return {"empty": not hyp.strip(), "latin_frac": round(latin / max(len(letters), 1), 3), "kannada_frac": round(kn / max(len(letters), 1), 3),
            "len_ratio": round(len(norm(hyp)) / max(len(norm(ref)), 1), 2), "repetition": rep or comp > 2.4,
            "has_punct": bool(re.search(r"[\.,?!।]", hyp))}

# ---------- model adapters -------------------------------------------------------------------
def split_quiet(wav, max_s=9.0, min_s=5.0, sr=16000):
    """Production-like chunking for Whisper: cut at the quietest 100 ms window between min_s and max_s."""
    out, i = [], 0; win = sr // 10
    while len(wav) - i > max_s * sr:
        a, b = i + int(min_s * sr), i + int(max_s * sr)
        e = [float(np.sqrt(np.mean(wav[j:j + win] ** 2))) for j in range(a, b, win)]
        cut = a + int(np.argmin(e)) * win
        out.append(wav[i:cut]); i = cut
    out.append(wav[i:]); return out


class Whisper:
    def __init__(self, model="large-v3", beam=1, tuned=False):
        self.tuned = tuned
        from app.transcription_service import get_transcriber
        self.t = get_transcriber(); self.t.load(model); self.m = self.t._get(model); self.name = f"whisper-{model}" + (f"-beam{beam}" if beam != 1 else "") + ("-tuned" if tuned else ""); self.beam = beam
        self.device = self.t.device
    def transcribe(self, wav):
        parts = []
        for ch in split_quiet(wav):
            kw = dict(temperature=[0.0, 0.2, 0.4], compression_ratio_threshold=2.0, repetition_penalty=1.1, no_repeat_ngram_size=4) if self.tuned else dict(temperature=0.0)
            segs, _ = self.m.transcribe(ch, language="kn", beam_size=self.beam, vad_filter=True, condition_on_previous_text=False,
                                        max_new_tokens=440, no_speech_threshold=0.6, **kw)
            parts.append(" ".join(s.text.strip() for s in segs))
        return " ".join(p for p in parts if p)

def make_model(name):
    if name.startswith("whisper-"):
        rest = name[8:]; tuned = rest.endswith("-tuned"); rest = rest.replace("-tuned", ""); beam = 5 if rest.endswith("-beam5") else 1
        return Whisper(rest.replace("-beam5", ""), beam, tuned)
    if name == "indic-conformer":
        from indic_conformer_adapter import IndicConformer   # written once the (gated) model is available
        return IndicConformer("kn")
    raise SystemExit(f"unknown model {name}")

# ---------- data ----------------------------------------------------------------------------
def read_wav(path):
    import av
    c = av.open(str(path)); rs = av.AudioResampler(format="s16", layout="mono", rate=16000); buf = b""
    for f in c.decode(audio=0):
        for r in rs.resample(f): buf += bytes(r.planes[0])[: r.samples * 2]
    return np.frombuffer(buf, dtype="<i2").astype(np.float32) / 32768

def build_manifest_fleurs(n=80, seed=0):
    d = HERE / "data" / "fleurs_kn"; rows = []
    for line in (d / "dev.tsv").read_text(encoding="utf-8").splitlines():
        c = line.split("\t")
        if len(c) < 7: continue
        f = next(d.rglob(c[1]), None)
        if f: rows.append({"id": c[0], "audio": str(f), "ref": c[2], "gender": c[6], "samples": int(c[5])})
    rng = np.random.RandomState(seed); rng.shuffle(rows); rows = rows[:n]
    for r in rows:
        r["duration"] = r["samples"] / 16000; r["rate_cps"] = len(norm(r["ref"])) / max(r["duration"], 0.1)
    q = np.quantile([r["rate_cps"] for r in rows], [1 / 3, 2 / 3])
    for r in rows:   # speaking-speed buckets from NATURAL variation between speakers (no synthetic time-stretching)
        r["tags"] = ["native-read", "slow" if r["rate_cps"] <= q[0] else "fast" if r["rate_cps"] > q[1] else "medium"]
    return rows

def main(argv):
    n = 80
    if "--n" in argv: i = argv.index("--n"); n = int(argv[i + 1]); del argv[i:i + 2]
    man, models = argv[0], argv[1:]
    rows = build_manifest_fleurs(n) if man == "fleurs" else [json.loads(l) for l in Path(man).read_text(encoding="utf-8").splitlines() if l.strip()]
    audio = {r["id"]: read_wav(r["audio"]) for r in rows}
    out = {"n": len(rows), "hours": round(sum(len(a) for a in audio.values()) / 16000 / 3600, 3), "models": {}}
    for mn in models:
        if mn.startswith("ext:"):       # hypotheses produced elsewhere (e.g. the conformer venv), scored identically
            ext = json.loads(Path(mn[4:]).read_text(encoding="utf-8")); m = type("Ext", (), {"device": "ext"})()
            m.transcribe = None
        else:
            m = make_model(mn); ext = None
        res = []; t0 = time.time(); dur = 0
        for r in rows:
            t1 = time.time()
            if ext is not None: hyp = ext[r["id"]]["hyp"]; el = ext[r["id"]]["sec"]
            else: hyp = m.transcribe(audio[r["id"]]); el = time.time() - t1
            dur += len(audio[r["id"]]) / 16000
            res.append({"id": r["id"], "tags": r["tags"], "ref": r["ref"], "hyp": hyp, "cer": cer(r["ref"], hyp), "wer": wer(r["ref"], hyp), "sec": el, "dur": len(audio[r["id"]]) / 16000, **diagnostics(r["ref"], hyp)})
        out["models"][mn] = {"device": getattr(m, "device", None), "rtf": round((sum(x["sec"] for x in res)) / dur, 3), "utts": res}
        c = np.array([x["cer"] for x in res]); print(f"{mn}: mean CER {c.mean():.3f}  median {np.median(c):.3f}  WER {np.mean([x['wer'] for x in res]):.3f}  RTF {out['models'][mn]['rtf']}", flush=True)
        del m
    tag = "_".join(re.sub(r"[^\w.-]", "", m.split("/")[-1].split("\\")[-1]) for m in models)
    (HERE / "results").mkdir(exist_ok=True); (HERE / "results" / f"kn_bench_{tag}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

if __name__ == "__main__":
    main(sys.argv[1:])
