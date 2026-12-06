"use client";

import { type FormEvent, useEffect, useRef, useState } from "react";
import { getJson, niceDate, tabs, useRequest, type Run, type Session, type Tab } from "./data";
import { Badge, Brand, Icon, RequestState } from "./ui";
import { Movements, Overview, Reconciliation } from "./controls";
import { Exports, History } from "./history";

type Route = { id: string | null; tab: Tab; row: number | null };
type DialogState = "new" | "correct" | "review";
const emptyRoute: Route = { id: null, tab: "overview", row: null };
const routes: Record<Tab, { title: string; context: string }> = {
  overview: { title: "Daily exposure", context: "Credit risk controls" },
  reconciliation: { title: "Reconciliation", context: "Source controls" },
  movements: { title: "Movements & limits", context: "Exposure assessment" },
  history: { title: "Run history", context: "Inputs and review" },
  exports: { title: "Control pack exports", context: "Run evidence" },
};

function routeFromHash(): Route {
  const match = window.location.hash.match(/^#run\/([a-f0-9]{24})\/(overview|reconciliation|movements|history|exports)(?:\/(\d+))?$/);
  if (!match) return emptyRoute;
  return { id: match[1], tab: match[2] as Tab, row: match[3] ? Number(match[3]) : null };
}

function goto(id: string, tab: Tab = "overview") {
  window.location.hash = `run/${id}/${tab}`;
}

const acceptedFiles = new Set([
  "prior_lending.csv", "prior_risk.csv", "current_lending.csv", "current_risk.csv", "fx.csv", "mapping.csv", "limits.csv",
]);
const maxFile = 16 * 1024 * 1024;
const maxBundle = 48 * 1024 * 1024;

function ActionDialog({ kind, run, close, complete }: {
  kind: DialogState; run: Run | null; close: () => void; complete: (id: string, tab: Tab, message: string) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  useEffect(() => { dialog.current?.showModal(); }, []);
  const title = { new: "Start a new run", correct: "Attach corrected input", review: "Record demo review" }[kind];

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    const values = new FormData(event.currentTarget);
    let destination: Tab = "overview";
    let message = "Input version published.";
    try {
      if (kind === "review" && run) {
        await getJson<Run>(`/api/runs/${run.id}/review`, undefined, {
          version: run.version, decision: values.get("decision"), note: values.get("note"),
        });
        complete(run.id, "history", "Demo review recorded.");
        return;
      }
      if (!files.length) throw new Error("Select at least one CSV file.");
      if (new Set(files.map(file => file.name)).size !== files.length) throw new Error("Select one file for each filename.");
      if (files.some(file => !acceptedFiles.has(file.name))) throw new Error("Use the exact filenames shown below.");
      if (files.some(file => file.size > maxFile) || files.reduce((total, file) => total + file.size, 0) > maxBundle) {
        throw new Error("The CSV files exceed the upload limit.");
      }
      const decoder = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true });
      const entries: [string, string][] = [];
      for (const file of files) {
        try { entries.push([file.name, decoder.decode(await file.arrayBuffer())]); }
        catch { throw new Error(`${file.name} could not be read as UTF-8 CSV.`); }
      }
      const csvs = Object.fromEntries(entries);
      const result = kind === "correct" && run
        ? await getJson<{ id: string; created: boolean }>(`/api/runs/${run.id}/corrections`, undefined, {
          files: csvs, note: values.get("note"),
        })
        : await getJson<{ id: string; created: boolean }>("/api/runs", undefined, {
          files: csvs, priorDate: values.get("prior"), asOf: values.get("asOf"),
        });
      if (kind === "correct") {
        message = "Corrected input version published.";
        destination = "overview";
      }
      if (!result.created) message = "Opened the existing run for these inputs.";
      complete(result.id, destination, message);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "The action could not be completed.");
    } finally {
      setBusy(false);
    }
  }
  return <dialog ref={dialog} className="action-dialog" aria-labelledby="dialog-title" onClose={close}
    onCancel={event => { if (busy) event.preventDefault(); }}>
    <form onSubmit={submit}>
      <div className="dialog-heading"><div><h2 id="dialog-title">{title}</h2>
        <p>{kind === "review" ? "Demo reviewer · This records a workflow decision." : "Demo analyst · Synthetic positions only."}</p></div>
        <button className="icon-button" aria-label="Close dialog" type="button" disabled={busy} onClick={close}><Icon name="close"/></button></div>
      {kind === "new" && <div className="date-fields">
        <label>Prior date<input name="prior" type="date" required defaultValue={run?.report.priorDate}/></label>
        <label>As-of date<input name="asOf" type="date" required defaultValue={run?.report.asOf}/></label>
      </div>}
      {kind === "review" ? <><label>Decision<select name="decision" required defaultValue={run?.report.validation === "validated" ? "acknowledged" : "returned"}>
        <option value="acknowledged" disabled={run?.report.validation !== "validated"}>Acknowledge control result</option>
        <option value="returned">Return for correction</option>
      </select></label><label>Review note<input name="note" maxLength={500} required placeholder="Record the reason for this decision"/></label></>
        : <>
          <label>CSV files<input type="file" multiple accept=".csv,text/csv" onChange={event => setFiles(Array.from(event.target.files ?? []))}/></label>
          {files.length > 0 && <p className="selected-files">{files.map(file => file.name).join(" · ")}</p>}
          <p className="dialog-hint">{kind === "new"
            ? "Use prior_lending.csv, prior_risk.csv, current_lending.csv, current_risk.csv, fx.csv, mapping.csv and limits.csv."
            : "Keep each original filename. The run inherits its dates and the other files."} Max 16 MiB per file.</p>
          {kind === "correct" && <label>Correction reason<input name="note" maxLength={500} required placeholder="Describe the change to the source evidence"/></label>}
        </>}
      {error && <p role="alert" className="form-error"><Icon name="warning" size={17}/>{error}</p>}
      <div className="dialog-actions"><button className="button secondary" type="button" onClick={close} disabled={busy}>Cancel</button>
        <button className="button primary" disabled={busy} type="submit">{busy ? "Saving…" :
          kind === "review" ? "Save review" : kind === "correct" ? "Publish correction" : "Reconcile inputs"}</button></div>
    </form>
  </dialog>;
}

export default function Workstation() {
  const [route, setRoute] = useState<Route>(emptyRoute);
  const [revision, setRevision] = useState(0);
  const [dialog, setDialog] = useState<DialogState | null>(null);
  const [notice, setNotice] = useState("");
  const [mobileOpen, setMobileOpen] = useState(false);
  const session = useRequest<Session>("/api/session", revision);
  const recent = useRequest<{ runs: { id: string }[] }>(session?.data && !session.data.demo && !route.id ? "/api/runs" : null, revision);
  const defaultId = session?.data?.demo?.original ?? recent?.data?.runs[0]?.id ?? null;
  const runId = route.id ?? defaultId;
  const current = useRequest<Run>(runId ? `/api/runs/${runId}` : null, revision);
  const run = current?.data ?? null;
  const data = session?.data;
  const page = routes[route.tab];

  useEffect(() => {
    function update() { setRoute(routeFromHash()); setMobileOpen(false); window.scrollTo(0, 0); }
    setRoute(routeFromHash());
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);

  function complete(id: string, tab: Tab, message: string) {
    setDialog(null);
    setNotice(message);
    setRevision(revision + 1);
    goto(id, tab);
  }

  return <div className="app-shell">
    <a className="skip-link" href="#main-content" onClick={event => {
      event.preventDefault(); document.getElementById("main-content")?.focus();
    }}>Skip to main content</a>
    <aside className={`sidebar ${mobileOpen ? "nav-open" : ""}`} aria-label="Workstation sidebar">
      <div className="brand-row">
        <a className="brand-link" href={defaultId ? `#run/${defaultId}/overview` : "#"} aria-label="LimitDesk overview"><Brand/></a>
        <button className="icon-button mobile-toggle" aria-label={mobileOpen ? "Close navigation" : "Open navigation"}
          aria-expanded={mobileOpen} aria-controls="workstation-nav" onClick={() => setMobileOpen(!mobileOpen)}>
          <Icon name={mobileOpen ? "close" : "menu"} size={21}/>
        </button>
      </div>
      <nav id="workstation-nav" aria-label="Workstation" className="navigation">
        <div className="nav-label">Workstation</div>
        {tabs.map(tab => runId ? <a key={tab.name} href={`#run/${runId}/${tab.name}`}
          aria-current={route.tab === tab.name ? "page" : undefined} onClick={() => setMobileOpen(false)}>
          <Icon name={tab.icon}/><span>{tab.title}</span>
        </a> : <span className="disabled-link" key={tab.name}><Icon name={tab.icon}/>{tab.title}</span>)}
      </nav>
      <div className="sidebar-foot">
        <span className="sidebar-divider"/>
        <div><span className="sandbox-dot"/>{data?.mutable ? "Local session" : "Demo workspace"}</div>
        <p>Synthetic credit portfolio</p>
      </div>
    </aside>

    <div className="work-area">
      <header className="topbar">
        <span className="breadcrumbs">Credit controls <Icon name="chevron" size={14}/><strong>{tabs.find(tab => tab.name === route.tab)?.title}</strong></span>
        <div className="top-actions">{run && <span className="run-stamp mono">RUN {run.id.slice(0, 8).toUpperCase()}</span>}
          {data?.mutable && <button className="button primary new-run" onClick={() => setDialog("new")}><Icon name="plus" size={17}/>New run</button>}
          {data && !data.mutable && <span className="read-only"><span className="sandbox-dot"/>Read-only demo</span>}
        </div>
      </header>
      <main id="main-content" className="content" tabIndex={-1}>
        {notice && <div className="success-toast" role="status"><Icon name="check"/>{notice}
          <button className="icon-button" aria-label="Dismiss message" onClick={() => setNotice("")}><Icon name="close" size={16}/></button></div>}
        <div className="page-heading">
          <div><p className="eyebrow">{page.context}</p><h1>{page.title}</h1>
            {run && <p className="page-subtitle">{run.report.scope === "COMMERCIAL" ? "Commercial lending portfolio" : run.report.scope} <span>·</span> {run.report.dataset}</p>}
          </div>
          {run && <div className="page-heading-side">
            <div className="date-display"><Icon name="clock" size={17}/><div><span>As-of date</span><strong>{niceDate(run.report.asOf)}</strong></div></div>
            {route.tab === "reconciliation" && data?.mutable && !run.childId && <button className="button secondary" onClick={() => setDialog("correct")}><Icon name="file" size={16}/>Attach correction</button>}
          </div>}
        </div>

        {!data || (runId && !run) || (data && !data.demo && !runId && !recent?.data)
          ? <RequestState error={session?.error ?? current?.error ?? recent?.error} retry={() => setRevision(revision + 1)}/>
          : !run ? <section className="surface panel empty"><Icon name="file" size={28}/><h2>No runs yet</h2>
            <p>Upload a pair of lending and risk snapshots with effective-dated reference files.</p>
            {data.mutable && <button className="button primary" onClick={() => setDialog("new")}><Icon name="plus"/>Start a new run</button>}
          </section>
            : <>
              {route.tab === "overview" && <Overview run={run} session={data} correct={() => setDialog("correct")}/>}
              {route.tab === "reconciliation" && <Reconciliation key={`${run.id}-${route.row}`} run={run} session={data} target={route.row}/>}
              {route.tab === "movements" && <Movements run={run} session={data}/>}
              {route.tab === "history" && <History run={run} mutable={data.mutable} revision={revision} review={() => setDialog("review")}/>}
              {route.tab === "exports" && <Exports run={run}/>}
              <footer className="content-footer"><span>LimitDesk · Independent portfolio project</span><span>Contract {run.report.contractVersion} <span aria-hidden="true">/</span> UTC</span></footer>
            </>}
      </main>
    </div>
    {dialog && <ActionDialog kind={dialog} run={run} close={() => setDialog(null)} complete={complete}/>}
  </div>;
}
