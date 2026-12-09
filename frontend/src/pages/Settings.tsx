import { useEffect, useState } from "react";
import { Cpu } from "lucide-react";
import { api, type Health } from "../lib/api";
import { langColor, useLanguages } from "../lib/languages";
import { useSettings, type Settings } from "../lib/settings";
import LanguageSelect from "../components/LanguageSelect";
import { PageHeader } from "../components/ui";

const Row = ({ title, hint, children }: { title: string; hint?: string; children: React.ReactNode }) => (
  <div className="flex flex-wrap items-center justify-between gap-4 py-4">
    <div className="max-w-md"><div className="text-sm font-medium text-slate-100">{title}</div>{hint && <div className="mt-0.5 text-xs text-slate-500">{hint}</div>}</div>{children}
  </div>
);
const Toggle = ({ on, onChange, label }: { on: boolean; onChange: (v: boolean) => void; label: string }) => (
  <button role="switch" aria-checked={on} aria-label={label} onClick={() => onChange(!on)} className={`relative h-6 w-11 rounded-full transition ${on ? "bg-accent" : "bg-ink-700"}`}>
    <span className={`absolute top-0.5 h-5 w-5 rounded-full bg-white transition-all ${on ? "left-[22px]" : "left-0.5"}`} /></button>
);
const Section = ({ title, children }: { title: string; children: React.ReactNode }) => (
  <section className="mb-10"><h2 className="label mb-1">{title}</h2><div className="divide-y divide-line border-t border-line">{children}</div></section>
);
const TIER: Record<string, { text: string; cls: string }> = {
  verified: { text: "Reliable (synthetic)", cls: "text-emerald-300 bg-emerald-400/10" },
  limited: { text: "Limited", cls: "text-amber-300 bg-amber-400/10" },
  poor: { text: "Low accuracy", cls: "text-rose-300 bg-rose-400/10" },
  unvalidated: { text: "Unvalidated", cls: "text-slate-300 bg-white/5" },
  unsupported: { text: "Not supported yet", cls: "text-slate-500 bg-white/5" },
};

export default function SettingsPage() {
  const { settings, update } = useSettings();
  const { caps } = useLanguages();
  const [health, setHealth] = useState<Health | null>(null);
  useEffect(() => { api.health().then(setHealth).catch(() => setHealth(null)); }, []);
  return (
    <div className="animate-in">
      <PageHeader title="Settings" subtitle="Stored in this browser" />

      <Section title="Transcription">
        <Row title="Default language" hint="Auto-detect identifies the language of each utterance and reports mixed-language speech. Choose a language manually for best accuracy when you know it.">
          <LanguageSelect value={settings.language} onChange={(v) => update({ language: v })} />
        </Row>
        <Row title="Speech model" hint="Auto uses the model that measured best for each language (small for fast languages, large-v3 where small fails). A fixed model applies to every language. First use of a model downloads it.">
          <select className="input !w-48" value={settings.model} onChange={(e) => update({ model: e.target.value as Settings["model"] })}>
            <option value="auto">Auto - best model per language</option>
            <option value="small">small (fast)</option><option value="medium">medium</option><option value="large-v3">large-v3 (most accurate)</option>
            <option value="base">base</option><option value="tiny">tiny</option>
          </select>
        </Row>
      </Section>

      <Section title="Recording">
        <Row title="Echo cancellation"><Toggle label="Echo cancellation" on={settings.echoCancellation} onChange={(v) => update({ echoCancellation: v })} /></Row>
        <Row title="Noise suppression"><Toggle label="Noise suppression" on={settings.noiseSuppression} onChange={(v) => update({ noiseSuppression: v })} /></Row>
        <Row title="Auto-save when recording stops" hint="Saves the transcript to history automatically."><Toggle label="Auto-save" on={settings.autoSave} onChange={(v) => update({ autoSave: v })} /></Row>
      </Section>

      <Section title={`Language support - model "${settings.model}"`}>
        <div className="py-4 text-xs leading-relaxed text-slate-500">
          Measured on <b className="text-slate-400">synthetic text-to-speech audio</b> only (character error rate, CER; lower is better). No language has been validated with native speakers yet,
          so treat every figure as an upper bound. {caps && !caps.measured && <span className="text-amber-300">No measurements exist for this model.</span>}
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead><tr className="label"><th className="py-2 pr-4 font-medium">Language</th><th className="py-2 pr-4 font-medium">Model</th><th className="py-2 pr-4 font-medium">Status</th><th className="py-2 pr-4 font-medium">CER</th><th className="py-2 font-medium">Auto-detect</th></tr></thead>
            <tbody className="divide-y divide-line">
              {(caps?.languages ?? []).map((l) => (
                <tr key={l.code}>
                  <td className="py-2.5 pr-4"><span className="mr-2 inline-block h-2 w-2 rounded-full" style={{ background: langColor(l.code) }} />{l.name} <span className="ml-1 text-xs text-slate-600">{l.native}</span></td>
                  <td className="py-2.5 pr-4 font-mono text-xs text-slate-500">{l.model_used ?? "-"}</td>
                  <td className="py-2.5 pr-4"><span className={`rounded px-2 py-0.5 text-xs ${TIER[l.tier].cls}`}>{TIER[l.tier].text}</span></td>
                  <td className="py-2.5 pr-4 font-mono text-xs text-slate-400">{l.synthetic_cer ?? "-"}</td>
                  <td className="py-2.5 text-xs text-slate-500">{l.auto_detect_reliable == null ? "-" : l.auto_detect_reliable ? "Correct in tests" : "Confused in tests"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {caps && <p className="py-4 text-xs text-slate-600">Also researched for future support: {caps.future.map((f) => f.name).join(", ")}.</p>}
      </Section>

      <section className="flex items-center gap-4 rounded-xl border border-line p-4">
        <Cpu className="text-accent" size={20} />
        <div className="text-sm"><div className="font-medium text-white">Backend</div>
          {health ? <div className="text-xs text-slate-500">API {health.status} · database {health.database} · {health.model_loaded ? `model loaded on ${health.device}` : "model loads on first recording"}</div>
            : <div className="text-xs text-rose-300">Backend unreachable</div>}</div>
      </section>
    </div>
  );
}
