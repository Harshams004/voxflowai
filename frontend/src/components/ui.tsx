import { AlertTriangle, Loader2, X } from "lucide-react";
import { useEffect, type ReactNode } from "react";

export const PageHeader = ({ title, subtitle, action }: { title: string; subtitle?: string; action?: ReactNode }) => (
  <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
    <div><h1 className="text-[26px] font-semibold tracking-tight text-white">{title}</h1>{subtitle && <p className="mt-1.5 text-sm text-slate-500">{subtitle}</p>}</div>
    {action}
  </div>
);
export const Spinner = ({ label = "Loading…" }: { label?: string }) => (
  <div className="flex items-center justify-center gap-2 py-16 text-sm text-slate-500"><Loader2 className="animate-spin" size={16} /> {label}</div>
);
export const ErrorBox = ({ message, onRetry }: { message: string; onRetry?: () => void }) => (
  <div role="alert" className="flex items-start gap-3 rounded-xl border border-rose-500/25 bg-rose-500/[.07] p-4 text-sm text-rose-200">
    <AlertTriangle size={17} className="mt-0.5 shrink-0" /><div className="flex-1">{message}</div>
    {onRetry && <button className="underline underline-offset-2" onClick={onRetry}>Retry</button>}
  </div>
);
export const Empty = ({ icon, title, hint, action }: { icon: ReactNode; title: string; hint?: string; action?: ReactNode }) => (
  <div className="flex flex-col items-center gap-2 py-16 text-center">
    <div className="grid h-11 w-11 place-items-center rounded-xl border border-line text-slate-500">{icon}</div>
    <p className="font-medium text-slate-200">{title}</p>{hint && <p className="max-w-sm text-sm text-slate-500">{hint}</p>}{action}
  </div>
);
export const Badge = ({ children, color }: { children: ReactNode; color?: string }) => (
  <span className="inline-flex items-center gap-1.5 rounded-full border border-line px-2.5 py-0.5 text-xs text-slate-300">
    {color && <span className="h-1.5 w-1.5 rounded-full" style={{ background: color }} />}{children}</span>
);
export function Modal({ title, onClose, children, wide }: { title: string; onClose: () => void; children: ReactNode; wide?: boolean }) {
  useEffect(() => {
    const k = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", k); return () => window.removeEventListener("keydown", k);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-50 grid place-items-center p-4" role="dialog" aria-modal="true" aria-label={title}>
      <div className="absolute inset-0 bg-black/70 backdrop-blur-sm" onClick={onClose} />
      <div className={`panel animate-in relative max-h-[90vh] w-full overflow-y-auto bg-ink-850 p-6 shadow-2xl shadow-black/60 ${wide ? "max-w-2xl" : "max-w-md"}`}>
        <div className="mb-5 flex items-center justify-between"><h2 className="text-lg font-semibold text-white">{title}</h2>
          <button onClick={onClose} aria-label="Close" className="text-slate-500 hover:text-white"><X size={18} /></button></div>
        {children}
      </div>
    </div>
  );
}
