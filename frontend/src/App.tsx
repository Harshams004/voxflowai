import { useEffect, useState } from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import { AudioWaveform, History, LayoutDashboard, Mic, Settings as Cog } from "lucide-react";
import { api, type Health } from "./lib/api";
import Dashboard from "./pages/Dashboard";
import Live from "./pages/Live";
import HistoryPage from "./pages/History";
import SettingsPage from "./pages/Settings";

const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/live", label: "Live Transcription", icon: Mic },
  { to: "/history", label: "Transcription History", icon: History },
  { to: "/settings", label: "Settings", icon: Cog },
];

function Status() {
  const [h, setH] = useState<Health | null | undefined>(undefined);
  useEffect(() => { const f = () => api.health().then(setH).catch(() => setH(null)); f(); const t = setInterval(f, 15000); return () => clearInterval(t); }, []);
  const ok = h?.status === "ok";
  return (
    <div className="flex items-center gap-2.5 px-3 py-3 text-xs text-slate-500" title={h ? `${h.model} · ${h.device ?? "model not loaded"}` : "Backend unreachable"}>
      <span className={`h-2 w-2 rounded-full ${h === undefined ? "bg-slate-600" : ok ? "bg-emerald-400" : "bg-rose-500"}`} />
      <span className="hidden lg:inline">{h === undefined ? "Connecting…" : ok ? `API online · ${h!.device ?? "idle"}` : h ? "Degraded" : "API offline"}</span>
    </div>
  );
}

export default function App() {
  return (
    <div className="flex h-full flex-col md:flex-row">
      <aside className="hidden shrink-0 flex-col border-r border-line bg-ink-900 md:flex md:w-[68px] lg:w-60">
        <div className="flex items-center gap-2.5 px-4 py-5 lg:px-5">
          <div className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-accent text-ink-950"><AudioWaveform size={18} strokeWidth={2.4} /></div>
          <span className="hidden text-[15px] font-semibold tracking-tight text-white lg:inline">VoxFlow <span className="text-accent">AI</span></span>
        </div>
        <nav className="flex flex-1 flex-col gap-0.5 px-2.5 lg:px-3">
          {NAV.map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={to} end={to === "/"} title={label}
              className={({ isActive }) => `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition ${isActive ? "bg-white/[.06] text-white" : "text-slate-500 hover:bg-white/[.03] hover:text-slate-200"}`}>
              <Icon size={18} className="shrink-0" /><span className="hidden lg:inline">{label}</span>
            </NavLink>
          ))}
        </nav>
        <Status />
      </aside>

      <main className="flex-1 overflow-y-auto pb-20 md:pb-0">
        <div className="mx-auto max-w-5xl px-5 py-8 sm:px-8 lg:py-10">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/live" element={<Live />} />
            <Route path="/history" element={<HistoryPage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="*" element={<p className="text-slate-500">Page not found.</p>} />
          </Routes>
        </div>
      </main>

      <nav className="fixed inset-x-0 bottom-0 z-30 flex justify-around border-t border-line bg-ink-900/95 py-1.5 backdrop-blur md:hidden">
        {NAV.map(({ to, label, icon: Icon }) => (
          <NavLink key={to} to={to} end={to === "/"} aria-label={label}
            className={({ isActive }) => `flex flex-col items-center gap-0.5 px-3 py-1.5 text-[10px] ${isActive ? "text-accent" : "text-slate-500"}`}>
            <Icon size={20} />{label.split(" ")[0]}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}
