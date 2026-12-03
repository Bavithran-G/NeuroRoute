export const ms = (v: number | null | undefined): string => {
  if (v === null || v === undefined) return "—";
  if (v < 1) return `${v.toFixed(2)} ms`;
  if (v < 1000) return `${v.toFixed(v < 10 ? 1 : 0)} ms`;
  return `${(v / 1000).toFixed(2)} s`;
};

export const num = (v: number | null | undefined): string => (v === null || v === undefined ? "—" : Intl.NumberFormat("en", { notation: v > 99999 ? "compact" : "standard" }).format(Math.round(v)));

export const usd = (v: number | null | undefined, known = true): string => {
  if (!known || v === null || v === undefined) return "unknown";
  if (v === 0) return "$0.00";
  return v < 0.01 ? `$${v.toFixed(5)}` : `$${v.toFixed(3)}`;
};

export const ago = (iso?: string | null): string => {
  if (!iso) return "—";
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 60) return `${Math.max(1, Math.round(s))}s ago`;
  if (s < 3600) return `${Math.round(s / 60)}m ago`;
  if (s < 86400) return `${Math.round(s / 3600)}h ago`;
  return new Date(iso).toLocaleDateString();
};

export const title = (s: string) => s.replace(/^field:/, "").replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

export const pct = (v: number | null | undefined) => (v === null || v === undefined ? "—" : `${Math.round(v * 100)}%`);
