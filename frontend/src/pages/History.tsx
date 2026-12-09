import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { ChevronLeft, ChevronRight, Download, Eye, FileText, Pencil, Search, Trash2 } from "lucide-react";
import { api, errMsg, type Page, type Transcription } from "../lib/api";
import { downloadTxt, fmtDate, fmtDuration } from "../lib/util";
import { langColor, useLanguages } from "../lib/languages";
import { Badge, Empty, ErrorBox, Modal, PageHeader, Spinner } from "../components/ui";

const PAGE_SIZE = 10;

export default function HistoryPage() {
  const [params, setParams] = useSearchParams();
  const [q, setQ] = useState(""); const [dq, setDq] = useState("");
  const [from, setFrom] = useState(""); const [to, setTo] = useState("");
  const [lang, setLang] = useState("");
  const { caps, names } = useLanguages();
  const [sort, setSort] = useState<"newest" | "oldest">("newest");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<Page | null>(null);
  const [err, setErr] = useState(""); const [loading, setLoading] = useState(true);
  const [view, setView] = useState<Transcription | null>(null);
  const [del, setDel] = useState<Transcription | null>(null);

  useEffect(() => { const h = setTimeout(() => { setDq(q); setPage(1); }, 300); return () => clearTimeout(h); }, [q]);

  const load = useCallback(() => {
    setLoading(true); setErr("");
    api.list({ q: dq, language: lang, date_from: from, date_to: to, sort, page, page_size: PAGE_SIZE })
      .then((d) => { if (d.items.length === 0 && d.total > 0 && page > 1) setPage(page - 1); else setData(d); })
      .catch((e) => setErr(errMsg(e))).finally(() => setLoading(false));
  }, [dq, lang, from, to, sort, page]);
  useEffect(load, [load]);

  useEffect(() => { // deep link from dashboard / live page
    const id = params.get("open");
    if (id) api.get(id).then(setView).catch(() => {}).finally(() => setParams({}, { replace: true }));
  }, [params, setParams]);

  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;
  const filtered = !!(dq || from || to || lang);

  return (
    <div className="animate-in">
      <PageHeader title="Transcription History" subtitle={data ? `${data.total} saved transcription${data.total === 1 ? "" : "s"}` : undefined} />
      <div className="mb-5 grid gap-2.5 sm:grid-cols-2 lg:grid-cols-[1fr_auto_auto_auto_auto]">
        <div className="relative"><Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-600" />
          <input className="input !pl-9" placeholder="Search title or content…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search" /></div>
        <select className="input" value={lang} onChange={(e) => { setLang(e.target.value); setPage(1); }} aria-label="Language">
          <option value="">All languages</option>
          {(caps?.languages ?? []).filter((l) => l.selectable).map((l) => <option key={l.code} value={l.code}>{l.name}</option>)}
          <option value="hinglish">Hinglish</option>
        </select>
        <input type="date" className="input" value={from} max={to || undefined} onChange={(e) => { setFrom(e.target.value); setPage(1); }} aria-label="From date" />
        <input type="date" className="input" value={to} min={from || undefined} onChange={(e) => { setTo(e.target.value); setPage(1); }} aria-label="To date" />
        <select className="input" value={sort} onChange={(e) => { setSort(e.target.value as "newest" | "oldest"); setPage(1); }} aria-label="Sort">
          <option value="newest">Newest first</option><option value="oldest">Oldest first</option></select>
      </div>

      {err && <ErrorBox message={err} onRetry={load} />}
      {loading && !data && <Spinner />}
      {data && (
        <div className={`panel transition-opacity ${loading ? "opacity-60" : ""}`}>
          {data.items.length === 0 ? (
            <Empty icon={<FileText size={22} />} title={filtered ? "No matching transcriptions" : "No transcriptions yet"}
              hint={filtered ? "Try a different search or date range." : "Record something on the Live Transcription page and save it."} />
          ) : (
            <ul className="divide-y divide-line">
              {data.items.map((t) => (
                <li key={t.id} className="flex flex-wrap items-center gap-3 px-5 py-4">
                  <button className="min-w-0 flex-1 text-left" onClick={() => setView(t)}>
                    <div className="truncate font-medium text-slate-100">{t.title}</div>
                    <div dir="auto" className="line-clamp-1 text-sm text-slate-500">{t.content || "—"}</div>
                    <div className="mt-1 text-xs text-slate-600">{fmtDate(t.created_at)} · {t.word_count} words · {fmtDuration(t.duration_seconds)}</div>
                  </button>
                  <Badge color={langColor(t.language?.split("+")[0])}>{t.language ? names(t.language) : "Language unknown"}</Badge>
                  <div className="flex gap-1">
                    <IconBtn label="View / edit" onClick={() => setView(t)}><Eye size={16} /></IconBtn>
                    <IconBtn label="Download TXT" onClick={() => downloadTxt(t.title, t.content)}><Download size={16} /></IconBtn>
                    <IconBtn label="Delete" danger onClick={() => setDel(t)}><Trash2 size={16} /></IconBtn>
                  </div>
                </li>
              ))}
            </ul>
          )}
          {pages > 1 && (
            <div className="flex items-center justify-between border-t border-line px-5 py-3 text-sm text-slate-400">
              <span>Page {page} of {pages}</span>
              <div className="flex gap-2">
                <button className="btn-ghost !px-2" disabled={page <= 1} onClick={() => setPage(page - 1)} aria-label="Previous page"><ChevronLeft size={16} /></button>
                <button className="btn-ghost !px-2" disabled={page >= pages} onClick={() => setPage(page + 1)} aria-label="Next page"><ChevronRight size={16} /></button>
              </div>
            </div>
          )}
        </div>
      )}

      {view && <ViewModal t={view} onClose={() => setView(null)} onSaved={(u) => { setView(u); load(); }} />}
      {del && <DeleteModal t={del} onClose={() => setDel(null)} onDeleted={() => { setDel(null); load(); }} />}
    </div>
  );
}

const IconBtn = ({ children, label, onClick, danger }: { children: React.ReactNode; label: string; onClick: () => void; danger?: boolean }) => (
  <button aria-label={label} title={label} onClick={onClick}
    className={`rounded-lg p-2 text-slate-400 transition hover:bg-white/10 ${danger ? "hover:text-red-400" : "hover:text-white"}`}>{children}</button>
);

function ViewModal({ t, onClose, onSaved }: { t: Transcription; onClose: () => void; onSaved: (t: Transcription) => void }) {
  const { names } = useLanguages();
  const [title, setTitle] = useState(t.title); const [content, setContent] = useState(t.content);
  const [saving, setSaving] = useState(false); const [err, setErr] = useState("");
  const dirty = title !== t.title || content !== t.content;
  const save = async () => {
    setSaving(true); setErr("");
    try { onSaved(await api.update(t.id, { title, content })); } catch (e) { setErr(errMsg(e)); } finally { setSaving(false); }
  };
  return (
    <Modal title="Transcription" onClose={onClose} wide>
      <div className="space-y-3">
        <label className="block text-xs text-slate-400">Title<input className="input mt-1" value={title} maxLength={255} onChange={(e) => setTitle(e.target.value)} /></label>
        <label className="block text-xs text-slate-400">Content<textarea dir="auto" className="input mt-1 min-h-56" value={content} onChange={(e) => setContent(e.target.value)} /></label>
        <p className="text-xs text-slate-500">{t.language ? names(t.language) : "Language unknown"} · {content.split(/\s+/).filter(Boolean).length} words · {fmtDuration(t.duration_seconds)} · created {fmtDate(t.created_at)}</p>
        {err && <ErrorBox message={err} />}
        <div className="flex justify-between gap-2 pt-2">
          <button className="btn-ghost" onClick={() => downloadTxt(title, content)}><Download size={16} /> Download</button>
          <div className="flex gap-2"><button className="btn-ghost" onClick={onClose}>Close</button>
            <button className="btn-primary" disabled={!dirty || saving || !title.trim()} onClick={save}><Pencil size={16} /> {saving ? "Saving…" : "Save changes"}</button></div>
        </div>
      </div>
    </Modal>
  );
}

function DeleteModal({ t, onClose, onDeleted }: { t: Transcription; onClose: () => void; onDeleted: () => void }) {
  const [busy, setBusy] = useState(false); const [err, setErr] = useState("");
  const go = async () => { setBusy(true); try { await api.remove(t.id); onDeleted(); } catch (e) { setErr(errMsg(e)); setBusy(false); } };
  return (
    <Modal title="Delete transcription?" onClose={onClose}>
      <p className="text-sm text-slate-400">“{t.title}” will be permanently deleted. This cannot be undone.</p>
      {err && <div className="mt-3"><ErrorBox message={err} /></div>}
      <div className="mt-5 flex justify-end gap-2"><button className="btn-ghost" onClick={onClose}>Cancel</button>
        <button className="btn-danger" disabled={busy} onClick={go}>{busy ? "Deleting…" : "Delete"}</button></div>
    </Modal>
  );
}
