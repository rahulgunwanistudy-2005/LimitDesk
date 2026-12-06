import type { ReactNode } from "react";
import { money, stateLabels, type Amount } from "./data";

const icons: Record<string, ReactNode> = {
  overview: <><rect x="3.5" y="4" width="17" height="16" rx="2" /><path d="M4 10h16m-9 0v10" /></>,
  reconcile: <><path d="M4 7h15m-3-3 3 3-3 3M20 17H5m3-3-3 3 3 3" /></>,
  movement: <><path d="M3 18h18M5 14l5-5 4 3 6-7m-4 0h4v4" /></>,
  history: <><path d="M3 12a9 9 0 1 1 2.7 6.5M3 12V6m0 6h6m3-5v5l4 2" /></>,
  download: <><path d="M12 3v12m-4-4 4 4 4-4M4 16v4h16v-4" /></>,
  warning: <><path d="M12 3 2.7 19h18.6L12 3Z" /><path d="M12 9v4m0 3h.01" /></>,
  check: <><circle cx="12" cy="12" r="9" /><path d="m8 12 3 3 5-6" /></>,
  arrow: <path d="M4 12h14m-5-5 5 5-5 5" />,
  chevron: <path d="m9 6 6 6-6 6" />,
  plus: <path d="M12 5v14M5 12h14" />,
  file: <><path d="M6 3h8l4 4v14H6zM14 3v5h4M9 12h6m-6 4h6" /></>,
  clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
  menu: <path d="M4 6h16M4 12h16M4 18h16" />,
  close: <path d="m6 6 12 12M18 6 6 18" />,
  filter: <path d="M4 7h16M7 12h10m-7 5h4" />,
  search: <><circle cx="10.5" cy="10.5" r="5.5" /><path d="m15 15 4 4" /></>,
};

export function Icon({ name, size = 18 }: { name: string; size?: number }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{icons[name]}</svg>;
}

export function Brand() {
  return <span className="brand"><span className="brand-mark" aria-hidden="true"><i/><i/><i/></span>LimitDesk<span className="brand-period">.</span></span>;
}

export function Badge({ state }: { state: string }) {
  const mode = ["validated", "on_time", "matched", "within_limit", "acknowledged"].includes(state) ? "good"
    : state === "confirmed_breach" ? "danger"
    : ["provisional", "potential_breach", "quarantined", "unmatched", "break", "late_feed", "missing", "empty"].includes(state) ? "warn"
    : "neutral";
  return <span className={`badge badge-${mode}`}><span aria-hidden="true" className="badge-dot"/>{stateLabels[state] ?? state.replaceAll("_", " ")}</span>;
}

export function NumberCell({ value, signed = false, base = false }: { value: Amount; signed?: boolean; base?: boolean }) {
  return <span className="number" title={value === null ? "Unavailable" : `USD ${value}`}>{money(value, !base, signed)}</span>;
}

export function RequestState({ error, retry, children }: { error?: string; retry: () => void; children?: ReactNode }) {
  return error ? <section className="request-state" role="alert"><Icon name="warning"/><div><strong>Could not load this view</strong><p>{error}</p></div>
    <button className="button secondary" onClick={retry}>Retry</button></section>
    : <section className="request-state" role="status"><span className="loading-dot"/>{children ?? "Loading run evidence…"}</section>;
}
