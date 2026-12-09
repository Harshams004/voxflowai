import { useEffect, useRef } from "react";

export default function Waveform({ analyser, active }: { analyser: AnalyserNode | null; active: boolean }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const c = ref.current!; const g = c.getContext("2d")!;
    let raf = 0; const data = new Uint8Array(analyser?.fftSize ?? 1024);
    const draw = () => {
      const dpr = window.devicePixelRatio || 1; const w = c.clientWidth * dpr, h = c.clientHeight * dpr;
      if (c.width !== w || c.height !== h) { c.width = w; c.height = h; }
      g.clearRect(0, 0, w, h);
      const bars = Math.max(24, Math.floor(c.clientWidth / 7)), bw = w / bars;
      if (analyser && active) analyser.getByteTimeDomainData(data);
      for (let i = 0; i < bars; i++) {
        let amp = 0.03;
        if (analyser && active) {
          const seg = Math.floor(data.length / bars); let m = 0;
          for (let j = 0; j < seg; j++) m = Math.max(m, Math.abs(data[i * seg + j] - 128) / 128);
          amp = Math.max(0.03, Math.min(1, m * 2.4));
        }
        const bh = amp * h;
        g.fillStyle = active ? `rgba(148,148,255,${0.4 + amp * 0.6})` : "rgba(100,116,139,.28)";
        g.beginPath(); g.roundRect(i * bw + bw * 0.25, (h - bh) / 2, bw * 0.5, bh, bw * 0.25); g.fill();
      }
      raf = requestAnimationFrame(draw);
    };
    draw(); return () => cancelAnimationFrame(raf);
  }, [analyser, active]);
  return <canvas ref={ref} className="h-16 w-full" aria-label="Audio waveform" />;
}
