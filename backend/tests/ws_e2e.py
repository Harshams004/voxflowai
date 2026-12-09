"""Manual e2e: stream a WAV to a running server in real time and print events with timestamps.
Usage: python tests/ws_e2e.py tests/samples/mix.wav hinglish"""
import asyncio, json, sys, time, wave
import websockets

async def main(path, lang, url="ws://localhost:8000/ws/transcribe"):
    w = wave.open(path); pcm = w.readframes(w.getnframes()); w.close()
    pcm += b"\x00\x00" * 16000 * 2  # trailing silence
    async with websockets.connect(url, max_size=None) as ws:
        await ws.send(json.dumps({"type": "start", "language": lang, "model": "small"}))
        t0 = time.time()
        ready = asyncio.Event()
        async def reader():
            async for m in ws:
                e = json.loads(m)
                print(f"[{time.time()-t0:5.1f}s] {e['type']:8} {e.get('language')} {e.get('text','')}")
                if e["type"] == "ready": ready.set(); t0_audio[0] = time.time()
                if e["type"] == "done": return
        t0_audio = [0]
        r = asyncio.create_task(reader())
        await ready.wait(); t0 = t0_audio[0]
        for i in range(0, len(pcm), 3200):
            await ws.send(pcm[i:i+3200]); await asyncio.sleep(0.1)
        await ws.send(json.dumps({"type": "stop"}))
        await r
asyncio.run(main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "auto"))
