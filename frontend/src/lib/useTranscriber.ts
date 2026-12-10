
import { useCallback, useEffect, useRef, useState } from "react";
import { WS_URL } from "./api";
import type { Settings } from "./settings";

export type Status = "idle" | "connecting" | "recording" | "finalizing";

export interface LangInfo {
  language: string | null;
  confidence: number | null;
  uncertain: boolean;
  alternatives?: { language: string; probability: number }[];
  source?: string;
  reason?: string | null;
  smoothed?: boolean;
}

export interface Seg {
  id: number;
  text: string;
  language: string | null;
  uncertain: boolean;
  confidence: number | null;
}

export interface LangSummary {
  languages: {
    language: string;
    seconds?: number | null;
    segments?: number;
    source: string;
  }[];
  mixed: boolean;
  switches: number;
  uncertain: boolean;
  segments: number;
}

interface ServerMsg {
  type: "ready" | "partial" | "final" | "languages" | "error" | "done";
  text?: string;
  language?: string | null;
  language_info?: LangInfo;
  message?: string;
  device?: string;
  segment_id?: number;
  summary?: LangSummary;
  languages?: LangSummary["languages"];
  mixed?: boolean;
  switches?: number;
  uncertain?: boolean;
  segments?: number;
}

/** Mic -> AudioWorklet (16 kHz PCM16) -> WebSocket -> partial/final text + language metadata. */
export function useTranscriber(settings: Settings) {
  const [status, setStatus] = useState<Status>("idle");
  const [segs, setSegs] = useState<Seg[]>([]);
  const [partial, setPartial] = useState("");
  const [partialInfo, setPartialInfo] = useState<LangInfo | null>(null);
  const [summary, setSummary] = useState<LangSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [seconds, setSeconds] = useState(0);
  const [device, setDevice] = useState<string | null>(null);
  const [analyser, setAnalyser] = useState<AnalyserNode | null>(null);

  const ws = useRef<WebSocket | null>(null);
  const ctx = useRef<AudioContext | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const timer = useRef<number>(0);
  const startedAt = useRef(0);
  const statusRef = useRef<Status>("idle");

  const setSt = (s: Status) => {
    statusRef.current = s;
    setStatus(s);
  };

  const teardownAudio = useCallback(() => {
    window.clearInterval(timer.current);
    stream.current?.getTracks().forEach((t) => t.stop());
    stream.current = null;
    ctx.current?.close().catch(() => {});
    ctx.current = null;
    setAnalyser(null);
  }, []);

  const start = useCallback(async () => {
    if (statusRef.current !== "idle") return;

    setError(null);
    setPartial("");
    setPartialInfo(null);
    setSeconds(0);

    if (!navigator.mediaDevices?.getUserMedia) {
      setError("Your browser cannot capture the microphone here (needs HTTPS or localhost).");
      return;
    }

    setSt("connecting");

    let media: MediaStream;

    try {
      media = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: settings.echoCancellation,
          noiseSuppression: settings.noiseSuppression,
        },
      });
    } catch (e) {
      const n = (e as DOMException).name;

      setError(
        n === "NotAllowedError" || n === "SecurityError"
          ? "Microphone permission was denied. Allow microphone access for this site in your browser settings, then try again."
          : n === "NotFoundError"
            ? "No microphone was found on this device."
            : "Could not access the microphone: " + (e as Error).message
      );

      setSt("idle");
      return;
    }

    stream.current = media;

    const sock = new WebSocket(WS_URL);
    sock.binaryType = "arraybuffer";
    ws.current = sock;

    let ready = false;

    sock.onopen = () => {
      sock.send(
        JSON.stringify({
          type: "start",
          language: settings.language,
          model: settings.model,
        })
      );
    };

    sock.onmessage = async (ev) => {
      let m: ServerMsg;

      // Safely validate the incoming JSON message.
      try {
        const parsed: unknown = JSON.parse(ev.data);

        if (
          typeof parsed !== "object" ||
          parsed === null ||
          Array.isArray(parsed) ||
          !("type" in parsed) ||
          typeof parsed.type !== "string"
        ) {
          throw new Error("Invalid WebSocket message");
        }

        m = parsed as ServerMsg;
      } catch {
        setError("Received an invalid message from the transcription server.");
        return;
      }

      if (m.type === "ready") {
        ready = true;
        setDevice(m.device ?? null);

        try {
          const ac = new AudioContext();
          ctx.current = ac;

          await ac.audioWorklet.addModule("/pcm-worklet.js");

          const src = ac.createMediaStreamSource(media);
          const an = ac.createAnalyser();

          an.fftSize = 1024;
          src.connect(an);
          setAnalyser(an);

          const node = new AudioWorkletNode(ac, "pcm-processor");

          node.port.onmessage = (e) => {
            if (
              sock.readyState === WebSocket.OPEN &&
              statusRef.current === "recording"
            ) {
              sock.send(e.data);
            }
          };

          src.connect(node);

          startedAt.current = Date.now();

          timer.current = window.setInterval(() => {
            setSeconds((Date.now() - startedAt.current) / 1000);
          }, 200);

          setSt("recording");
        } catch (e) {
          setError("Audio pipeline failed: " + (e as Error).message);
          sock.close();
        }
      } else if (m.type === "partial") {
        setPartial(m.text ?? "");

        if (m.language_info) {
          setPartialInfo(m.language_info);
        }
      } else if (m.type === "final") {
        if (m.text) {
          setSegs((s) => [
            ...s,
            {
              id: m.segment_id ?? s.length,
              text: m.text!,
              language: m.language ?? null,
              uncertain: !!m.language_info?.uncertain,
              confidence: m.language_info?.confidence ?? null,
            },
          ]);
        }

        setPartial("");
      } else if (m.type === "languages") {
        setSummary({
          languages: m.languages ?? [],
          mixed: !!m.mixed,
          switches: m.switches ?? 0,
          uncertain: !!m.uncertain,
          segments: m.segments ?? 0,
        });
      } else if (m.type === "error") {
        setError(m.message ?? "Server error");
      } else if (m.type === "done") {
        if (m.summary) {
          setSummary(m.summary);
        }
      }
    };

    sock.onerror = () => {
      setError((e) => e ?? "Could not connect to the transcription server.");
    };

    sock.onclose = () => {
      teardownAudio();

      if (!ready && statusRef.current === "connecting") {
        setError(
          (e) => e ?? "Could not connect to the transcription server. Is the backend running?"
        );
      } else if (statusRef.current === "recording") {
        setError((e) => e ?? "Connection to the server was lost.");
      }

      setSt("idle");
      setPartial("");
      ws.current = null;
    };
  }, [settings, teardownAudio]);

  const stop = useCallback(() => {
    if (statusRef.current === "recording") {
      setSt("finalizing");
      window.clearInterval(timer.current);

      stream.current?.getTracks().forEach((t) => t.stop());

      if (ws.current?.readyState === WebSocket.OPEN) {
        ws.current.send(JSON.stringify({ type: "stop" }));
      } else {
        ws.current?.close();
      }
    } else if (statusRef.current === "connecting") {
      ws.current?.close();
    }
  }, []);

  const clear = useCallback(() => {
    setSegs([]);
    setPartial("");
    setPartialInfo(null);
    setSummary(null);
    setSeconds(0);
    setError(null);
  }, []);

  /** Replace the transcript with user-edited text (language tags of individual segments are dropped). */
  const replaceText = useCallback((text: string) => {
    setSegs(
      text.trim()
        ? [
            {
              id: 0,
              text,
              language: null,
              uncertain: false,
              confidence: null,
            },
          ]
        : []
    );
  }, []);

  useEffect(() => {
    return () => {
      ws.current?.close();
      teardownAudio();
    };
  }, [teardownAudio]);

  return {
    status,
    segs,
    partial,
    partialInfo,
    summary,
    error,
    seconds,
    device,
    analyser,
    start,
    stop,
    clear,
    replaceText,
    setError,
  };
}
