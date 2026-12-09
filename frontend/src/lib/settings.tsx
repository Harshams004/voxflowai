import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

export interface Settings {
  model: "auto" | "tiny" | "base" | "small" | "medium" | "large-v3";
  language: string;       // "auto" | "hinglish" | ISO code from /api/languages
  echoCancellation: boolean;
  noiseSuppression: boolean;
  autoSave: boolean;
}
export const DEFAULTS: Settings = { model: "auto", language: "auto", echoCancellation: true, noiseSuppression: true, autoSave: false };

const Ctx = createContext<{ settings: Settings; update: (p: Partial<Settings>) => void }>(null!);

export function SettingsProvider({ children }: { children: ReactNode }) {
  const [settings, set] = useState<Settings>(() => {
    try { return { ...DEFAULTS, ...JSON.parse(localStorage.getItem("voxflow.settings") ?? "{}") }; } catch { return DEFAULTS; }
  });
  useEffect(() => localStorage.setItem("voxflow.settings", JSON.stringify(settings)), [settings]);
  return <Ctx.Provider value={{ settings, update: (p) => set((s) => ({ ...s, ...p })) }}>{children}</Ctx.Provider>;
}
export const useSettings = () => useContext(Ctx);
