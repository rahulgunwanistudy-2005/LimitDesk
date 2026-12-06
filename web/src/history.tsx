import { useState } from "react";
import { feedNames, niceDate, stateLabels, useRequest, type HistoryRun, type Run } from "./data";
import { Badge, Icon, NumberCell, RequestState } from "./ui";

function RunSide({ run, label }: { run: Run; label: string }) {
  const r = run.report;
  return <article className="revision">
    <div className="revision-head"><h3>{label}</h3><Badge state={r.validation}/></div>
    <dl>
      <div><dt>Run ID</dt><dd className="mono">{run.id}</dd></div>
      <div><dt>Exposure USD M</dt><dd><NumberCell value={r.limits[0].exposureUsd}/></dd></div>
      <div><dt>Reported risk USD M</dt><dd><NumberCell value={r.feeds.current_risk.reportedUsd}/></dd></div>
      <div><dt>Open data exceptions</dt><dd>{r.exceptionCount}</dd></div>
      <div><dt>Limit assessment</dt><dd>{stateLabels[r.limits[0].status]}</dd></div>
      <div><dt>Review decision</dt><dd>{run.decision ? stateLabels[run.decision] : "Awaiting demo review"}</dd></div>
    </dl>
    <small>Result digest · SHA-256</small><code className="digest">{r.resultDigest}</code>
    <a className="text-action" href={`#run/${run.id}/overview`}>Open run<Icon name="arrow" size={16}/></a>
  </article>;
}

export function History({ run, mutable, revision, review }: { run: Run; mutable: boolean; revision: number; review: () => void }) {
  const [retry, setRetry] = useState(0);
  const counterpart = run.parentId ?? run.childId;
  const related = useRequest<Run>(counterpart ? `/api/runs/${counterpart}` : null, revision + retry);
  const recent = useRequest<{ runs: HistoryRun[] }>("/api/runs", revision + retry);
  const pair = related?.data ? run.parentId ? [related.data, run] : [run, related.data] : [run];
  return <>
    <section className="surface panel">
      <div className="panel-heading"><div><h2>Input versions</h2><p>{niceDate(run.report.asOf)} · Result digests exclude review actions</p></div><Icon name="history"/></div>
      <div className="revision-grid">
        {pair.map((item, i) => <RunSide key={item.id} run={item} label={pair.length > 1
          ? i === 0 ? item.parentId ? "Previous revision" : "Original run" : "Corrected run"
          : item.parentId ? "Corrected run" : "Original run"}/>)}
        {counterpart && !related?.data && <RequestState error={related?.error} retry={() => setRetry(retry + 1)}/>}
        {!counterpart && <div className="revision no-revision"><strong>No correction submitted</strong><p>A corrected input version will appear next to the original run.</p></div>}
      </div>
    </section>
    <div className="history-grid">
      <section className="surface panel">
        <div className="panel-heading"><div><h2>Operator actions</h2><p>Demo roles · UTC timestamps</p></div>
          {mutable && !run.childId && <button className="button secondary small" onClick={review}>Record review</button>}</div>
        {pair.map(item => <div className="action-stream" key={item.id}>
          <h3>{item.parentId ? "Corrected" : "Original"} · <span className="mono">{item.id.slice(0, 10)}</span></h3>
          {item.events.map(event => <article className="event" key={event.sequence}>
            <span className="event-mark" aria-hidden="true"/>
            <div><strong>{stateLabels[event.kind]}</strong><p>{event.note}</p>
              <small>{event.role} · {event.created_at.slice(0, 16).replace("T", " ")} UTC</small></div>
          </article>)}
        </div>)}
      </section>
      <section className="surface panel">
        <div className="panel-heading"><div><h2>Input provenance</h2><p>Exact source bytes for the selected run</p></div><Icon name="file"/></div>
        <ul className="provenance">
          {Object.entries(run.report.inputs).map(([slot, item]) => <li key={slot}>
            <a href={`/api/runs/${run.id}/inputs/${item.filename}`}>{feedNames[slot] ?? item.filename}<Icon name="download" size={15}/></a>
            <small>{item.rows} rows · {item.filename}</small>
            <code className="digest">{item.sha256}</code>
          </li>)}
        </ul>
      </section>
    </div>
    <section className="surface panel">
      <div className="panel-heading"><div><h2>Recent runs</h2><p>Open a run to see its snapshots and decision</p></div></div>
      {!recent?.data ? <RequestState error={recent?.error} retry={() => setRetry(retry + 1)}/>
        : <div className="table-wrap" tabIndex={0} role="region" aria-label="Scrollable table"><table>
          <thead><tr><th>Run</th><th>Business date</th><th>Controls</th><th>Limit assessment</th></tr></thead>
          <tbody>{recent.data.runs.map(item => <tr key={item.id} className={item.id === run.id ? "selected" : ""}>
            <th scope="row"><a className="plain-link mono" href={`#run/${item.id}/history`}>{item.id.slice(0, 10)}</a>
              <small>{item.parent_id ? "Correction" : "Original"}</small></th>
            <td>{niceDate(item.as_of)}</td><td><Badge state={item.validation}/></td>
            <td><Badge state={item.limit_status}/></td></tr>)}</tbody>
        </table></div>}
    </section>
  </>;
}

const formats = [
  { kind: "pdf", title: "Daily control pack", description: "One-page brief with the decision, exposure bridge and input fingerprints.", unit: "USD millions", format: "PDF" },
  { kind: "xlsx", title: "Control workbook", description: "Source evidence, reconciliation, movement, limits and inspectable formulas.", unit: "USD", format: "XLSX" },
  { kind: "csv", title: "Exception register", description: "Exception flags, impacted rows, known USD impact and corrective actions.", unit: "USD", format: "CSV" },
];

export function Exports({ run }: { run: Run }) {
  const r = run.report;
  return <section className="surface panel export-panel">
    <div className="panel-heading"><div><h2>Download run evidence</h2><p>{niceDate(r.asOf)} · Run {run.id.slice(0, 10)} · {r.dataset}</p></div><Badge state={r.validation}/></div>
    {formats.map(item => <article className="export-row" key={item.kind}>
      <span className="file-tile"><Icon name="file" size={23}/></span>
      <div><h3>{item.title}</h3><p>{item.description}</p></div>
      <small>{item.format} · {item.unit}</small>
      <a className="button secondary" href={`/api/runs/${run.id}/export/${item.kind}`} download><Icon name="download" size={16}/>Download {item.format}</a>
    </article>)}
  </section>;
}
