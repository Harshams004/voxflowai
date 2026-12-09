import { Check, ChevronDown, Search } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useLanguages, langColor } from "../lib/languages";
import type { LangCap } from "../lib/api";

const TAG: Record<string, string> = { limited: "Limited", poor: "Low accuracy", unvalidated: "Unvalidated", unsupported: "Not supported yet" };

export default function LanguageSelect({ value, onChange, disabled }: { value: string; onChange: (v: string) => void; disabled?: boolean }) {
  const { caps, name } = useLanguages();
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const h = (e: MouseEvent) => !ref.current?.contains(e.target as Node) && setOpen(false);
    document.addEventListener("mousedown", h); return () => document.removeEventListener("mousedown", h);
  }, []);

  const groups = useMemo(() => {
    const match = (l: LangCap) => !q || (l.name + " " + l.native + " " + l.code).toLowerCase().includes(q.toLowerCase());
    const all = (caps?.languages ?? []).filter(match);
    return [
      { title: "Reliable in our tests (synthetic)", items: all.filter((l) => l.tier === "verified") },
      { title: "Works with reduced accuracy", items: all.filter((l) => ["limited", "poor", "unvalidated"].includes(l.tier)) },
      { title: "Not supported yet", items: all.filter((l) => l.tier === "unsupported") },
    ].filter((g) => g.items.length);
  }, [caps, q]);

  const pick = (v: string) => { onChange(v); setOpen(false); setQ(""); };
  const modes = (caps?.modes ?? [{ code: "auto", name: "Auto-detect" }, { code: "hinglish", name: "Hinglish (Roman script)" }])
    .filter((m) => !q || m.name.toLowerCase().includes(q.toLowerCase()));

  return (
    <div className="relative" ref={ref}>
      <button type="button" disabled={disabled} onClick={() => setOpen((o) => !o)} aria-haspopup="listbox" aria-expanded={open}
        className="btn-ghost !justify-between min-w-[200px] !bg-ink-900">
        <span className="flex items-center gap-2"><span className="h-2 w-2 rounded-full" style={{ background: value === "auto" ? "#7c7cff" : langColor(value) }} />{name(value)}</span>
        <ChevronDown size={15} className="text-slate-500" />
      </button>
      {open && (
        <div role="listbox" className="animate-in absolute left-0 z-30 mt-2 w-[300px] overflow-hidden rounded-xl border border-line bg-ink-850 shadow-2xl shadow-black/50">
          <div className="relative border-b border-line p-2">
            <Search size={14} className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-500" />
            <input autoFocus className="input !border-0 !bg-transparent !pl-8" placeholder="Search languages" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          <div className="max-h-80 overflow-y-auto p-1.5">
            {modes.map((m) => <Row key={m.code} active={value === m.code} onClick={() => pick(m.code)} dot={m.code === "auto" ? "#7c7cff" : langColor("hinglish")}
              label={m.name} sub={m.code === "auto" ? "Detects each utterance, shows mixed languages" : "Hindi + English in Roman script"} />)}
            {groups.map((g) => (
              <div key={g.title}>
                <div className="label px-2.5 pb-1 pt-3">{g.title}</div>
                {g.items.map((l) => (
                  <Row key={l.code} active={value === l.code} disabled={!l.selectable} onClick={() => pick(l.code)} dot={langColor(l.code)}
                    label={l.name} sub={l.native} tag={l.auto_detect_confused_as ? "Auto-detect unreliable" : TAG[l.tier]} />
                ))}
              </div>
            ))}
            {!modes.length && !groups.length && <p className="p-4 text-center text-sm text-slate-500">No match</p>}
          </div>
        </div>
      )}
    </div>
  );
}

function Row({ label, sub, tag, dot, active, disabled, onClick }: { label: string; sub?: string; tag?: string; dot: string; active: boolean; disabled?: boolean; onClick: () => void }) {
  return (
    <button role="option" aria-selected={active} disabled={disabled} onClick={onClick}
      className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-sm transition enabled:hover:bg-white/[.05] disabled:cursor-not-allowed disabled:opacity-40">
      <span className="h-2 w-2 shrink-0 rounded-full" style={{ background: dot }} />
      <span className="flex-1 truncate text-slate-200">{label}{sub && <span className="ml-2 text-xs text-slate-500">{sub}</span>}</span>
      {tag && <span className="rounded bg-white/5 px-1.5 py-0.5 text-[10px] text-slate-400">{tag}</span>}
      {active && <Check size={14} className="text-accent" />}
    </button>
  );
}
