import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, type LangCap, type LangCaps } from "./api";
import { useSettings } from "./settings";

interface Ctx { caps: LangCaps | null; error: boolean; byCode: Record<string, LangCap>; name: (code?: string | null) => string; names: (codes: string) => string }
const C = createContext<Ctx>(null!);

export function LanguagesProvider({ children }: { children: ReactNode }) {
  const { settings } = useSettings();
  const [caps, setCaps] = useState<LangCaps | null>(null);
  const [error, setError] = useState(false);
  useEffect(() => { setError(false); api.languages(settings.model).then(setCaps).catch(() => setError(true)); }, [settings.model]);
  const value = useMemo<Ctx>(() => {
    const byCode = Object.fromEntries((caps?.languages ?? []).map((l) => [l.code, l]));
    const name = (c?: string | null) => (!c ? "Unknown" : c === "hinglish" ? "Hinglish" : c === "auto" ? "Auto-detect" : byCode[c]?.name ?? c.toUpperCase());
    return { caps, error, byCode, name, names: (codes) => (codes ? codes.split("+").map(name).join(" + ") : "Not detected") };
  }, [caps, error]);
  return <C.Provider value={value}>{children}</C.Provider>;
}
export const useLanguages = () => useContext(C);

// Deterministic accent per language so the same language always has the same colour.
const HUES = [262, 199, 152, 32, 340, 172, 48, 222, 300, 12];
export const langHue = (code?: string | null) => {
  if (!code) return 215;
  let h = 0; for (const ch of code) h = (h * 31 + ch.charCodeAt(0)) % 997;
  return HUES[h % HUES.length];
};
export const langColor = (code?: string | null, l = 68) => `hsl(${langHue(code)} 75% ${l}%)`;
