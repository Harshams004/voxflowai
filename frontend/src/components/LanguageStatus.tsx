import { AlertCircle, Languages, Shuffle } from "lucide-react";
import { useLanguages, langColor } from "../lib/languages";
import type { LangInfo, LangSummary, Seg } from "../lib/useTranscriber";

/** Honest language read-out: detected language(s), mixed-language state, or "uncertain". */
export default function LanguageStatus({ mode, summary, info, segs, active, hasPartial }:
  { mode: string; summary: LangSummary | null; info: LangInfo | null; segs: Seg[]; active: boolean; hasPartial: boolean }) {
  const { name, caps } = useLanguages();
  // Languages that our measurements show auto-detect mislabels as the detected one (e.g. Marathi heard as Hindi).
  const confusable = (code: string) => (caps?.languages ?? []).filter((l) => l.auto_detect_confused_as === code).map((l) => l.name);
  const langs = summary?.languages ?? [];
  const codes = langs.map((l) => l.language);
  const mixed = !!summary?.mixed;
  const hasText = segs.length > 0 || hasPartial;
  let title: string, detail: string | null = null, tone: "idle" | "ok" | "warn" = "idle";

  if (mode === "hinglish") { title = "Hinglish (selected)"; detail = "Hindi + English mix, written in Roman script"; tone = "ok"; }
  else if (mode !== "auto") {
    title = codes.length > 1 ? `Detected languages: ${codes.map(name).join(" + ")}` : `Language: ${name(mode)} (selected)`;
    tone = "ok"; if (mixed) detail = "Mixed language - English words found in the text";
  } else if (codes.length > 1) {
    title = `Detected languages: ${codes.map(name).join(" + ")}`; detail = `Mixed language · ${summary!.switches} language change${summary!.switches === 1 ? "" : "s"}`; tone = "ok";
  } else if (codes.length === 1) {
    title = `Detected language: ${name(codes[0])}`; tone = "ok";
    const c = info?.confidence; if (c != null && !info?.uncertain) detail = `Confidence ${(c * 100).toFixed(0)}%`;
    const alts = (info?.alternatives ?? []).filter((a) => a.probability >= 0.1).map((a) => `${name(a.language)} ${(a.probability * 100).toFixed(0)}%`);
    if (alts.length) detail = (detail ? detail + " · " : "") + "Also possible: " + alts.join(", ");
  } else if (summary?.uncertain || (hasText && info?.uncertain)) {
    title = "Language detection uncertain"; tone = "warn";
    const alts = [info?.language ? { language: info.language, probability: info.confidence ?? 0 } : null, ...(info?.alternatives ?? [])].filter(Boolean) as { language: string; probability: number }[];
    detail = alts.length ? "Closest matches: " + alts.slice(0, 3).map((a) => `${name(a.language)} ${(a.probability * 100).toFixed(0)}%`).join(", ") : "Not enough clear speech to decide";
  } else {
    title = active ? "Listening - detecting language…" : "Language: Auto-detect"; detail = active ? "Needs about a second of speech" : "The language is identified while you speak";
  }
  const now = mode === "auto" && active && info?.language && !info.uncertain && !codes.includes(info.language) ? info.language : null;

  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2" aria-live="polite">
      <div className={`grid h-9 w-9 place-items-center rounded-lg ${tone === "warn" ? "bg-amber-500/10 text-amber-300" : "bg-accent/10 text-accent"}`}>
        {tone === "warn" ? <AlertCircle size={18} /> : mixed || codes.length > 1 ? <Shuffle size={18} /> : <Languages size={18} />}
      </div>
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2 text-sm font-medium text-white">
          {title}
          {mixed && <span className="rounded-full bg-accent/15 px-2 py-0.5 text-[11px] font-medium text-accent">Status: Mixed language</span>}
        </div>
        {detail && <div className={`text-xs ${tone === "warn" ? "text-amber-300/80" : "text-slate-500"}`}>{detail}</div>}
        {mode === "auto" && codes.length > 0 && confusable(codes[0]).length > 0 && (
          <div className="mt-0.5 text-xs text-amber-300/70">In our tests auto-detect labelled {confusable(codes[0]).join(", ")} speech as {name(codes[0])}. If that is wrong, choose the language manually.</div>
        )}
      </div>
      {segs.length > 1 && (
        <div className="ml-auto flex items-center gap-1" title="Language of each finalized segment, in order">
          {segs.slice(-14).map((s) => (
            <span key={s.id} className="h-2 w-5 rounded-full" style={{ background: s.uncertain || !s.language ? "#475569" : langColor(s.language) }} title={s.uncertain ? "uncertain" : name(s.language)} />
          ))}
        </div>
      )}
      {now && <span className="text-xs text-slate-500">now: <span style={{ color: langColor(now) }}>{name(now)}</span></span>}
    </div>
  );
}
