import { useEffect, useState } from "react";

export type Amount = string | null;
export type Tab = "overview" | "reconciliation" | "movements" | "history" | "exports";
export const tabs: { name: Tab; title: string; icon: string }[] = [
  { name: "overview", title: "Overview", icon: "overview" },
  { name: "reconciliation", title: "Reconciliation", icon: "reconcile" },
  { name: "movements", title: "Movements & limits", icon: "movement" },
  { name: "history", title: "Run history", icon: "history" },
  { name: "exports", title: "Exports", icon: "download" },
];

export const feedNames: Record<string, string> = {
  prior_lending: "Prior lending", prior_risk: "Prior risk reporting",
  current_lending: "Lending system", current_risk: "Risk reporting",
};

export const stateLabels: Record<string, string> = {
  validated: "Validated", provisional: "Provisional", confirmed_breach: "Confirmed breach",
  potential_breach: "Potential breach", within_limit: "Within limit", at_limit: "At limit",
  inconclusive: "Inconclusive", on_time: "On time", missing: "Missing", empty: "Empty",
  late_feed: "Late", early_feed: "Before cutoff", generation_time: "Timing exception",
  matched: "Matched", break: "Variance", unmatched: "Unmatched", quarantined: "Quarantined",
  acknowledged: "Acknowledged", returned: "Returned", corrected: "Correction published",
  published: "Run published",
};

export type Session = {
  mutable: boolean;
  demo: { original: string; corrected: string } | null;
  flagLabels: Record<string, string>;
  flagActions: Record<string, string>;
};
export type Feed = {
  state: string; generatedAt: string | null; rows: number; excludedRows: number; reportedUsd: Amount;
  eligibleUsd: Amount; excludedReportedUsd: Amount; unknownReportedRows: number; unknownExcludedRows: number;
};
export type Limit = {
  scope: string; group: string; currency: string | null; effectiveFrom: string | null;
  limitUsd: Amount; exposureUsd: Amount; headroomUsd: Amount; breachUsd: Amount;
  utilizationPercent: Amount; status: string; flag: string | null;
};
export type Driver = {
  facility: string; group: string; priorRecordId: string | null; currentRecordId: string | null;
  changeUsd: Amount; drawdowns: Amount; repayments: Amount; fx: Amount; residual: Amount;
};
export type Report = {
  asOf: string; priorDate: string; scope: string; contractVersion: string; rulesVersion: string; dataset: string;
  resultDigest: string; validation: string; exceptionCount: number; toleranceUsd: string;
  feeds: Record<string, Feed>;
  feedIssues: { feed: string; asOf: string; flags: string[] }[];
  breaks: Record<"prior" | "current", { signedUsd: Amount; grossUsd: Amount }>;
  inputs: Record<string, { filename: string; sha256: string; bytes: number; rows: number }>;
  movement: {
    priorUsd: Amount; currentUsd: Amount; changeUsd: Amount; drawdowns: Amount; repayments: Amount;
    fx: Amount; residual: Amount; drivers: Driver[]; driverCount: number;
  };
  limits: Limit[];
};
export type Run = {
  id: string; parentId: string | null; childId: string | null; createdAt: string; version: number;
  decision: string | null; report: Report;
  events: { sequence: number; created_at: string; kind: string; role: string; note: string }[];
};
export type HistoryRun = {
  id: string; parent_id: string | null; validation: string; limit_status: string; as_of: string;
  exception_count: number; decision: string | null;
};
export type Evidence = {
  feed: string; line: number; original: Record<string, string>; sourceUsd: Amount; normalizedUsd: Amount;
  trustedRate: Amount; trustedDate: string | null; group: string | null; flags: string[];
};
export type ReconRow = {
  index: number; asOf: string; scope: string | null; facility: string | null; group: string | null;
  state: string; flags: string[]; signedUsd: Amount; grossUsd: Amount; duplicateExcessLendingUsd: Amount;
  duplicateExcessRiskUsd: Amount; sourceFxEffectUsd: Amount; lendingCount: number; riskCount: number; lending: Evidence[]; risk: Evidence[];
};
export type Rows = { rows: ReconRow[]; total: number };

export function money(value: Amount, millions = true, signed = false): string {
  if (value == null) return "—";
  const negative = value.startsWith("-");
  const [integer, fraction = ""] = value.replace(/^-/, "").split(".");
  let cents = BigInt(integer) * 100n + BigInt(fraction.padEnd(2, "0").slice(0, 2));
  if (millions) cents = (cents + 500000n) / 1000000n;
  const whole = (cents / 100n).toLocaleString("en-US");
  const decimals = (cents % 100n).toString().padStart(2, "0");
  const sign = cents === 0n ? "" : negative ? "−" : signed ? "+" : "";
  return `${sign}${whole}.${decimals}`;
}

export function niceDate(value: string): string {
  const result = new Date(value.length === 10 ? value + "T00:00:00Z" : value);
  if (!Number.isFinite(result.getTime())) return value;
  return new Intl.DateTimeFormat("en-GB", {
    day: "2-digit", month: "short", year: "numeric", timeZone: "UTC",
  }).format(result);
}

export async function getJson<T>(url: string, signal?: AbortSignal, body?: object): Promise<T> {
  const timer = AbortSignal.timeout(body ? 60000 : 12000);
  const requestSignal = signal ? AbortSignal.any([timer, signal]) : timer;
  try {
    const result = await fetch(url, {
      signal: requestSignal,
      ...(body ? {
        method: "POST", body: JSON.stringify(body),
        headers: { "Content-Type": "application/json", "X-LimitDesk-Action": "local" },
      } : {}),
    });
    if (!result.ok) {
      const data = await result.json().catch(() => ({}));
      const detail = typeof data.detail === "string" ? data.detail : `Request failed (HTTP ${result.status}).`;
      throw new Error(detail);
    }
    return await result.json();
  } catch (error) {
    if (timer.aborted) throw new Error("The request timed out. Check the run before retrying.");
    if (error instanceof TypeError) throw new Error("The server could not be reached. Try again.");
    throw error;
  }
}

export function useRequest<T>(url: string | null, revision = 0) {
  const [state, setState] = useState<{ url: string; revision: number; data?: T; error?: string }>();
  useEffect(() => {
    if (!url) return;
    const controller = new AbortController();
    getJson<T>(url, controller.signal).then(
      data => setState({ url, revision, data }),
      (error: Error) => {
        if (!controller.signal.aborted) setState({ url, revision, error: error.message });
      },
    );
    return () => controller.abort();
  }, [url, revision]);
  return state?.url === url && state.revision === revision ? state : undefined;
}
