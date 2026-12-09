import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { History, Mic } from "lucide-react";
import { api, errMsg, type Stats } from "../lib/api";
import { langColor, useLanguages } from "../lib/languages";
import { fmtDate, fmtDuration } from "../lib/util";
import { Badge, Empty, ErrorBox, PageHeader, Spinner } from "../components/ui";

export default function Dashboard() {
  const [stats, setStats] = useState<Stats | null>(null);
  const [err, setErr] = useState("");
  const nav = useNavigate();
  const { names, name } = useLanguages();
  const load = useCallback(() => { setErr(""); api.stats().then(setStats).catch((e) => setErr(errMsg(e))); }, []);
  useEffect(load, [load]);

  const tiles = stats && [
    { label: "Transcriptions", value: stats.total_transcriptions },
    { label: "Recording sessions", value: stats.total_sessions },
    { label: "Words transcribed", value: stats.total_words.toLocaleString() },
    { label: "Audio time", value: fmtDuration(stats.total_duration_seconds) },
  ];
  const maxLang = Math.max(1, ...(stats?.by_language.map((l) => l.count) ?? [1]));

  return (
    <div className="animate-in">
      <PageHeader title="Dashboard" subtitle="Your speech-to-text activity"
        action={<button className="btn-primary" onClick={() => nav("/live?autostart=1")}><Mic size={15} /> Quick Start Recording</button>} />
      {err && <ErrorBox message={err} onRetry={load} />}
      {!stats && !err && <Spinner />}
      {stats && (
        <>
          <div className="grid grid-cols-2 divide-line overflow-hidden rounded-xl border border-line bg-ink-900 sm:grid-cols-4 sm:divide-x">
            {tiles!.map((t) => (
              <div key={t.label} className="p-5"><div className="text-3xl font-semibold tracking-tight text-white">{t.value}</div><div className="mt-1 text-xs text-slate-500">{t.label}</div></div>
            ))}
          </div>

          <div className="mt-8 grid gap-8 lg:grid-cols-[1fr_260px]">
            <section>
              <div className="mb-3 flex items-center justify-between"><h2 className="label">Recent transcriptions</h2><Link to="/history" className="text-xs text-accent hover:underline">View all</Link></div>
              <div className="panel">
                {stats.recent.length === 0 ? (
                  <Empty icon={<History size={20} />} title="No transcriptions yet" hint="Record something and save it to see it here."
                    action={<Link to="/live" className="btn-primary mt-2">Start recording</Link>} />
                ) : (
                  <ul className="divide-y divide-line">
                    {stats.recent.map((t) => (
                      <li key={t.id}>
                        <Link to={`/history?open=${t.id}`} className="flex items-center gap-4 px-5 py-3.5 transition hover:bg-white/[.025]">
                          <div className="min-w-0 flex-1">
                            <div className="truncate text-sm font-medium text-slate-100">{t.title}</div>
                            <div dir="auto" className="truncate text-sm text-slate-500">{t.content || "—"}</div>
                          </div>
                          <Badge color={langColor(t.language?.split("+")[0])}>{t.language ? names(t.language) : "Language unknown"}</Badge>
                          <div className="hidden text-right text-xs text-slate-600 sm:block">{fmtDate(t.created_at)}<br />{t.word_count} words</div>
                        </Link>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </section>
            <section>
              <h2 className="label mb-3">Languages used</h2>
              {stats.by_language.length === 0 ? <p className="text-sm text-slate-600">No data yet.</p> : (
                <ul className="space-y-3">
                  {stats.by_language.slice(0, 8).map((l) => (
                    <li key={l.language}>
                      <div className="mb-1 flex justify-between text-sm"><span className="text-slate-300">{l.language === "unknown" ? "Not detected" : name(l.language)}</span><span className="text-slate-600">{l.count}</span></div>
                      <div className="h-1 rounded-full bg-ink-700"><div className="h-1 rounded-full" style={{ width: `${(l.count / maxLang) * 100}%`, background: langColor(l.language) }} /></div>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        </>
      )}
    </div>
  );
}
