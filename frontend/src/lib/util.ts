export const fmtDuration = (s: number) => {
  const t = Math.round(s);
  return `${String(Math.floor(t / 60)).padStart(2, "0")}:${String(t % 60).padStart(2, "0")}`;
};
export const fmtDate = (iso: string) =>
  new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
export const langLabel = (l: string | null | undefined) =>
  ({ en: "English", hi: "Hindi", hinglish: "Hinglish" } as Record<string, string>)[l ?? ""] ?? (l ? l.toUpperCase() : "Auto");

export function downloadTxt(title: string, content: string) {
  const blob = new Blob([content], { type: "text/plain;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = (title.replace(/[^\w\-. ]+/g, "_").trim() || "transcription") + ".txt";
  a.click();
  URL.revokeObjectURL(a.href);
}
