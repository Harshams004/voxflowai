"""Generate synthetic eval audio with edge-tts (dev-only; `pip install edge-tts`, needs internet).
Writes 16 kHz mono WAVs to tests/samples/lang/. Usage: python eval/gen_samples.py"""
import asyncio, io, sys, wave
from pathlib import Path
import av, edge_tts, numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from corpus import MIXED, PLAIN, VOICES

OUT = Path(__file__).parent.parent / "tests" / "samples" / "lang"

async def tts(text, voice) -> bytes:
    data = b""
    async for ch in edge_tts.Communicate(text, voice).stream():
        if ch["type"] == "audio": data += ch["data"]
    return data

def to_pcm(mp3: bytes) -> np.ndarray:
    c = av.open(io.BytesIO(mp3)); rs = av.AudioResampler(format="s16", layout="mono", rate=16000); buf = b""
    for f in c.decode(audio=0):
        for r in rs.resample(f): buf += bytes(r.planes[0])[: r.samples * 2]
    return np.frombuffer(buf, dtype="<i2")

def save(name, pcm):
    with wave.open(str(OUT / f"{name}.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(pcm.tobytes())

async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    clips = {}
    for lang, text in PLAIN.items():
        clips[f"{lang}_plain"] = to_pcm(await tts(text, VOICES[lang]))
    for lang, text in MIXED.items():
        clips[f"{lang}_mixed"] = to_pcm(await tts(text, VOICES[lang]))
    for k, v in clips.items(): save(k, v)
    gap = np.zeros(int(16000 * 1.0), dtype="<i2")
    # one recording that switches language: kn -> en -> kn, and hi -> en -> hi, ta -> te
    for name, seq in {"switch_kn_en_kn": ["kn_plain", "en_plain", "kn_plain"],
                      "switch_hi_en_hi": ["hi_plain", "en_plain", "hi_plain"],
                      "switch_ta_te": ["ta_plain", "te_plain"]}.items():
        parts = []
        for s in seq: parts += [clips[s], gap]
        save(name, np.concatenate(parts))
    print("wrote", len(list(OUT.glob("*.wav"))), "files")
asyncio.run(main())
