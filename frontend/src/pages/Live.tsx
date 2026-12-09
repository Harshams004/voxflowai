import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Check, Copy, Download, Info, Loader2, Mic, Pencil, Save, Square, Trash2 } from "lucide-react";
import { api, errMsg } from "../lib/api";
import { langColor, useLanguages } from "../lib/languages";
import { useSettings } from "../lib/settings";
import { useTranscriber } from "../lib/useTranscriber";
import { downloadTxt, fmtDuration } from "../lib/util";
import LanguageSelect from "../components/LanguageSelect";
import LanguageStatus from "../components/LanguageStatus";
import Waveform from "../components/Waveform";
import { ErrorBox, PageHeader } from "../components/ui";

const defaultTitle = () => "Recording " + new Date().toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });

export default function Live() {
  const { settings, update } = useSettings();
  const { name, byCode } = useLanguages();
  const t = useTranscriber(settings);
  const [title, setTitle] = useState(defaultTitle);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState<string | null>(null);
  const [saveErr, setSaveErr] = useState("");
  const [copied, setCopied] = useState(false);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const [params] = useSearchParams();
  const boxRef = useRef<HTMLDivElement>(null);

  const text = useMemo(() => t.segs.map((s) => s.text).join(" "), [t.segs]);
  const active = t.status === "recording";
  const busy = t.status !== "idle";
  const words = text.split(/\s+/).filter(Boolean).length;

  useEffect(() => { if (params.get("autostart")) void t.start(); /* eslint-disable-next-line */ }, []);
  useEffect(() => { boxRef.current?.scrollTo({ top: boxRef.current.scrollHeight }); }, [text, t.partial]);

  // Language label stored with the recording, e.g. "kn+en"; null when detection was uncertain.
  const langValue = (): string | null => {
    if (settings.language === "hinglish") return "hinglish";
    const codes = t.summary?.languages.map((l) => l.language) ?? [];
    if (codes.length) return codes.join("+");
    return settings.language !== "auto" ? settings.language : null;
  };

  const save = async () => {
    const content = editing ? draft : text;
    if (!content.trim()) return;
    setSaving(true); setSaveErr("");
    try {
      const rec = await api.create({ title: title.trim() || defaultTitle(), content, language: langValue(), duration_seconds: Math.round(t.seconds * 10) / 10 });
      setSaved(rec.id); setEditing(false);
    } catch (e) { setSaveErr(errMsg(e)); } finally { setSaving(false); }
  };

  const prev = useRef(t.status);
  useEffect(() => {
    if (prev.current !== "idle" && t.status === "idle" && settings.autoSave && text.trim() && !t.error) void save();
    prev.current = t.status; // eslint-disable-next-line
  }, [t.status]);

  const copy = async () => { await navigator.clipboard.writeText(editing ? draft : text); setCopied(true); setTimeout(() => setCopied(false), 1500); };
  const begin = () => { setSaved(null); setSaveErr(""); setEditing(false); setTitle(defaultTitle()); if (t.segs.length) t.clear(); void t.start(); };
  const toggleEdit = () => { if (editing) { t.replaceText(draft); setEditing(false); } else { setDraft(text); setEditing(true); } };

  const tier = settings.language !== "auto" && settings.language !== "hinglish" ? byCode[settings.language]?.tier : undefined;
  const statusLabel = { idle: "Ready", connecting: "Loading speech models (first use takes a while)…", recording: "Recording", finalizing: "Finalizing…" }[t.status];

  return (
    <div className="animate-in">
      <PageHeader title="Live Transcription" subtitle="Speak naturally - VoxFlow transcribes as you talk and identifies the language."
        action={<LanguageSelect value={settings.language} onChange={(v) => update({ language: v })} disabled={busy} />} />

      {t.error && <div className="mb-5"><ErrorBox message={t.error} /></div>}
      {(tier === "limited" || tier === "poor" || tier === "unvalidated") && (
        <div className="mb-5 flex items-start gap-2.5 rounded-xl border border-amber-500/20 bg-amber-500/[.06] p-3.5 text-sm text-amber-200/90">
          <Info size={16} className="mt-0.5 shrink-0" />
          <span>{tier === "unvalidated" ? `${name(settings.language)} has not been measured with the "${settings.model}" model.` :
            `Accuracy for ${name(settings.language)} is ${tier === "poor" ? "low" : "limited"} with the "${settings.model}" model in our synthetic tests (CER ${byCode[settings.language]?.synthetic_cer}).`}
            {settings.model !== "large-v3" && " A larger model in Settings may help."}</span>
        </div>
      )}

      <section className="panel overflow-hidden">
        <div className="flex flex-col items-center gap-6 px-6 py-8 sm:flex-row sm:gap-8 sm:px-10">
          <button onClick={active ? t.stop : begin} disabled={t.status === "finalizing"} aria-label={active ? "Stop recording" : "Start recording"}
            className={`grid h-24 w-24 shrink-0 place-items-center rounded-full transition focus:outline-none focus-visible:ring-4 focus-visible:ring-accent/40 disabled:opacity-60 ${active ? "bg-rose-500 text-white pulse-ring" : "bg-accent text-ink-950 hover:bg-[#9494ff]"}`}>
            {t.status === "connecting" || t.status === "finalizing" ? <Loader2 size={34} className="animate-spin" /> : active ? <Square size={28} fill="currentColor" /> : <Mic size={36} />}
          </button>
          <div className="w-full min-w-0 flex-1">
            <div className="mb-2 flex items-center justify-between">
              <span className="flex items-center gap-2 text-sm text-slate-300">
                <span className={`h-2 w-2 rounded-full ${active ? "bg-rose-500 blink" : busy ? "bg-amber-400 blink" : "bg-slate-600"}`} />{statusLabel}
                {t.device && <span className="text-xs text-slate-600">{settings.model} · {t.device}</span>}
              </span>
              <span className="font-mono text-2xl tabular-nums text-white">{fmtDuration(t.seconds)}</span>
            </div>
            <Waveform analyser={t.analyser} active={active} />
            <div className="mt-4 flex gap-2">
              <button className="btn-primary" onClick={begin} disabled={busy}><Mic size={15} /> Start Recording</button>
              <button className="btn-danger" onClick={t.stop} disabled={!active}><Square size={14} /> Stop Recording</button>
            </div>
          </div>
        </div>
        <div className="border-t border-line bg-ink-850 px-6 py-4 sm:px-10">
          <LanguageStatus mode={settings.language} summary={t.summary} info={t.partialInfo} segs={t.segs} active={active} hasPartial={!!t.partial} />
        </div>
      </section>

      <section className="mt-6">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="label">Transcript</h2><span className="text-xs text-slate-600">{words} words</span>
        </div>
        {editing ? (
          <textarea dir="auto" className="input min-h-56 resize-y !text-base leading-relaxed" value={draft} onChange={(e) => setDraft(e.target.value)} />
        ) : (
          <div ref={boxRef} dir="auto" className="panel min-h-56 max-h-[28rem] overflow-y-auto p-5 text-base leading-[1.8]" aria-live="polite">
            {t.segs.map((s, i) => {
              const showTag = settings.language === "auto" && s.language && (i === 0 || t.segs[i - 1].language !== s.language);
              return (
                <span key={s.id}>
                  {showTag && <span className="mr-1.5 rounded px-1.5 py-0.5 align-middle text-[10px] font-medium uppercase" style={{ color: s.uncertain ? "#94a3b8" : langColor(s.language), background: "rgba(255,255,255,.04)" }}>{s.uncertain ? "?" : s.language}</span>}
                  <span className="text-slate-100">{s.text} </span>
                </span>
              );
            })}
            <span className="italic text-accent/80">{t.partial}</span>
            {!t.segs.length && !t.partial && <span className="text-slate-600">{active ? "Listening… start speaking." : busy ? "Preparing…" : "Press Start Recording and speak. Text appears here while you talk."}</span>}
          </div>
        )}
        <p className="mt-2 text-xs text-slate-600">Bright text is final. <span className="italic text-accent/80">Italic</span> text is still being recognised and may change. Final text can revise the partial wording.</p>

        <div className="mt-5 flex flex-wrap items-center gap-2">
          <input className="input !w-64" value={title} onChange={(e) => setTitle(e.target.value)} aria-label="Title" maxLength={255} />
          <button className="btn-primary" onClick={save} disabled={!(editing ? draft : text).trim() || busy || saving}>{saving ? <Loader2 size={15} className="animate-spin" /> : <Save size={15} />} Save</button>
          <button className="btn-ghost" onClick={copy} disabled={!text}>{copied ? <Check size={15} /> : <Copy size={15} />} {copied ? "Copied" : "Copy"}</button>
          <button className="btn-ghost" onClick={() => downloadTxt(title, editing ? draft : text)} disabled={!text}><Download size={15} /> Download TXT</button>
          <button className="btn-ghost" onClick={toggleEdit} disabled={busy || !text}><Pencil size={15} /> {editing ? "Done" : "Edit"}</button>
          <button className="btn-ghost" onClick={() => { t.clear(); setSaved(null); setEditing(false); }} disabled={busy || (!text && !t.error)}><Trash2 size={15} /> Clear</button>
        </div>
        {saveErr && <div className="mt-3"><ErrorBox message={saveErr} /></div>}
        {saved && <p className="mt-3 text-sm text-emerald-400">Saved. <Link className="underline underline-offset-2" to={`/history?open=${saved}`}>View in history</Link></p>}
      </section>
    </div>
  );
}
