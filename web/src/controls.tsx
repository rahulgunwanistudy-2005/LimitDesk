import { useEffect, useRef, useState } from "react";
import { feedNames, money, niceDate, stateLabels, useRequest, type Feed, type ReconRow, type Rows, type Run, type Session } from "./data";
import { Badge, Icon, NumberCell, RequestState } from "./ui";

function OnTime({ feed }: { feed: Feed }) {
  return <><Badge state={feed.state}/>{feed.generatedAt && <span className="feed-time number">
    {feed.generatedAt.match(/T(\d\d:\d\d)/)?.[1] ?? feed.generatedAt} UTC
  </span>}</>;
}

function strip(run: Run, tab: string) {
  return `#run/${run.id}/${tab}`;
}

export function Overview({ run, session, correct }: { run: Run; session: Session; correct: () => void }) {
  const { report: r } = run;
  const limit = r.limits[0];
  const issueRows = useRequest<Rows>(`/api/runs/${run.id}/rows?state=exceptions&period=all&limit=4`);
  const issueCount = r.exceptionCount;
  const provisional = r.validation === "provisional";
  const header = stateLabels[limit.status];
  const alert = limit.status === "confirmed_breach" ? "danger" : provisional || limit.flag ? "warn" : "good";
  const headline = provisional ? "Data validation required before sign-off"
    : limit.flag ? session.flagLabels[limit.flag] : limit.status === "confirmed_breach" ? "Exposure exceeds the effective policy limit"
    : "Source controls are complete";
  const description = provisional
    ? `${issueCount} open ${issueCount === 1 ? "exception" : "exceptions"}. The lending total can inform escalation while the source evidence is corrected.`
    : limit.flag ? session.flagActions[limit.flag]
    : limit.status === "confirmed_breach"
      ? `Validated exposure is $${money(limit.breachUsd)}M above the limit. Record the escalation in the run history.`
      : "Lending and risk reporting reconciled within the configured tolerance.";
  return <>
    <section className={`decision-banner decision-${alert}`} aria-labelledby="decision-heading">
      <span className="decision-icon"><Icon name={alert === "good" ? "check" : "warning"} size={23}/></span>
      <div className="decision-copy">
        <Badge state={limit.status}/>
        <h2 id="decision-heading">{headline}</h2>
        <p>{description}</p>
      </div>
      <a className="button banner-action" href={strip(run, provisional ? "reconciliation" : "movements")}>
        {provisional ? "Inspect exceptions" : "View limit"}<Icon name="arrow"/>
      </a>
    </section>

    <section className="metrics surface" aria-label="Exposure and policy totals in USD millions">
      <div className="metric primary-metric"><span>{provisional ? "Provisional exposure" : "Validated exposure"}</span>
        <strong><NumberCell value={limit.exposureUsd}/></strong><small>USD millions · Eligible lending</small></div>
      <div className="metric"><span>Policy limit</span><strong><NumberCell value={limit.limitUsd}/></strong>
        <small>{limit.effectiveFrom ? `Effective ${niceDate(limit.effectiveFrom)}` : "Effective limit unavailable"}</small></div>
      <div className="metric"><span>Utilization</span><strong className={limit.status.includes("breach") ? "emphasis" : ""}>
        {limit.utilizationPercent ? `${limit.utilizationPercent}%` : "—"}</strong><small>{header}</small></div>
      <div className="metric"><span>Headroom</span><strong><NumberCell value={limit.headroomUsd}/></strong>
        <small>USD millions · Limit less exposure</small></div>
    </section>

    <div className="overview-grid">
      <section className="surface panel source-panel">
        <div className="panel-heading"><div><h2>Source snapshots</h2><p>{niceDate(r.asOf)} · Delivered by 18:00 UTC</p></div><Icon name="clock" size={20}/></div>
        <div className="table-wrap" tabIndex={0} role="region" aria-label="Scrollable table"><table>
          <thead><tr><th>Source</th><th>Freshness</th><th className="numeric">Reported USD M</th></tr></thead>
          <tbody>{["current_lending", "current_risk"].map(key => {
            const feed = r.feeds[key];
            return <tr key={key}><th scope="row">{feedNames[key]}<small>{feed.rows} rows · {feed.excludedRows} excluded</small></th>
              <td><OnTime feed={feed}/></td><td className="numeric"><NumberCell value={feed.reportedUsd}/>
                {feed.unknownReportedRows > 0 && <small>{feed.unknownReportedRows} unknown</small>}</td></tr>;
          })}</tbody>
        </table></div>
        <div className="source-note">Report totals retain source values, including known amounts from quarantined rows.</div>
      </section>
      <section className="surface panel issue-panel">
        <div className="panel-heading"><div><h2>{provisional ? "Open exceptions" : "Control readiness"}</h2>
          <p>{provisional ? `${issueCount} items requiring attention` : "Facility reconciliation complete"}</p></div>
          <Badge state={r.validation}/></div>
        {r.feedIssues.slice(0, 3).map(item => <div className="issue-list-item" key={item.feed}>
          <span className="facility-tile"><Icon name="clock" size={16}/></span>
          <div><strong>{feedNames[item.feed]}</strong><small>{item.flags.map(flag => session.flagLabels[flag]).join(" · ")}</small></div>
        </div>)}
        {issueRows?.data?.rows.map(row => <a href={`${strip(run, "reconciliation")}/${row.index}`} className="issue-list-item" key={row.index}>
          <span className="facility-tile">{row.facility ?? "?"}</span>
          <div><strong>{row.facility ? `Facility ${row.facility}` : "Unmapped source row"}</strong><small>{session.flagLabels[row.flags[0]]}</small></div>
          <Icon name="chevron" size={16}/>
        </a>)}
        {issueCount > 0 && !issueRows && <p className="inline-note" role="status">Loading row exceptions…</p>}
        {issueRows?.error && <p className="inline-note" role="alert">{issueRows.error}</p>}
        {!provisional && <p className="inline-note">{limit.flag ? session.flagActions[limit.flag] : "No open data exceptions. The exposure and limit can be used in the daily control pack."}</p>}
        <div className="panel-footer">
          {run.childId ? <a className="text-action" href={`#run/${run.childId}/overview`}>Open corrected run<Icon name="arrow" size={16}/></a>
            : session.mutable && provisional ? <button className="text-action" onClick={correct}>Attach corrected input<Icon name="arrow" size={16}/></button>
              : <a className="text-action" href={strip(run, "history")}>Review run history<Icon name="arrow" size={16}/></a>}
        </div>
      </section>
    </div>
  </>;
}

function reported(rows: ReconRow["lending"], count: number) {
  if (rows.length === 0) return <span className="muted">—</span>;
  if (count > 1) return <span className="muted">{count} source rows</span>;
  return <NumberCell value={rows[0].sourceUsd}/>;
}

function EvidencePanel({ row, session, panel }: {
  row: ReconRow | undefined; session: Session; panel: React.RefObject<HTMLElement | null>;
}) {
  if (!row) return <aside ref={panel} className="surface panel evidence" tabIndex={-1}>
    <h2>Source evidence</h2><p>Select a facility to inspect its original records and approved conversion.</p></aside>;
  return <aside ref={panel} className="surface panel evidence" tabIndex={-1} aria-labelledby="evidence-title">
    <div className="panel-heading"><div><h2 id="evidence-title">{row.facility ? `Facility ${row.facility}` : "Unmapped row"}</h2>
      <p>{[row.group ?? "Group unavailable", niceDate(row.asOf)].join(" · ")}</p></div><Badge state={row.state}/></div>
    {row.flags.length > 0 && <div className="evidence-actions">
      {row.flags.map(flag => <div key={flag}><strong>{session.flagLabels[flag]}</strong><p>{session.flagActions[flag]}</p></div>)}
    </div>}
    <dl className="evidence-metrics">
      <div><dt>Signed variance USD M</dt><dd><NumberCell value={row.signedUsd} signed/></dd></div>
      <div><dt>Known duplicate excess USD M</dt><dd><NumberCell value={row.duplicateExcessRiskUsd ?? row.duplicateExcessLendingUsd}/></dd></div>
      <div><dt>Source FX effect USD M</dt><dd><NumberCell value={row.sourceFxEffectUsd} signed/></dd></div>
    </dl>
    {[...row.lending, ...row.risk].map((item, i) => <div className="record" key={`${item.feed}-${item.line}-${i}`}>
      <div className="record-heading"><small>{feedNames[item.feed]} · CSV line {item.line}</small>
        <strong className="mono">{item.original.record_id || "Record ID unavailable"}</strong></div>
      <dl>
        <div><dt>Source alias</dt><dd>{item.original.source_scope || "—"} / {item.original.source_facility_id || "—"}</dd></div>
        <div><dt>Drawn principal</dt><dd>{item.original.currency || "—"} {item.original.principal || "—"}</dd></div>
        <div><dt>Original reported USD</dt><dd><NumberCell value={item.sourceUsd} base/></dd></div>
        {item.sourceUsd === null && item.original.reported_usd && <div><dt>Original field</dt><dd>{item.original.reported_usd}</dd></div>}
        <div><dt>Source FX · effective</dt><dd>{item.original.reported_fx || "—"} · {item.original.reported_fx_date || "—"}</dd></div>
        <div><dt>Approved FX · effective</dt><dd>{item.trustedRate ?? "—"} · {item.trustedDate ?? "—"}</dd></div>
        <div><dt>Trusted normalized USD</dt><dd><NumberCell value={item.normalizedUsd} base/></dd></div>
      </dl>
    </div>)}
    {row.lendingCount + row.riskCount > row.lending.length + row.risk.length &&
      <p className="inline-note">Showing the first 25 records per source. The workbook and original input downloads include all records.</p>}
  </aside>;
}

export function Reconciliation({ run, session, target }: { run: Run; session: Session; target: number | null }) {
  const [period, setPeriod] = useState(target === null ? "current" : "all");
  const [state, setState] = useState("all");
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState<number | null>(target);
  const [again, retry] = useState(0);
  const panel = useRef<HTMLElement>(null);
  useEffect(() => {
    const handle = setTimeout(() => setQuery(search.trim()), 250);
    return () => clearTimeout(handle);
  }, [search]);
  const url = `/api/runs/${run.id}/rows?period=${period}&state=${state}&offset=${offset}&search=${encodeURIComponent(query)}`;
  const records = useRequest<Rows>(url, again);
  const anchored = useRequest<{ row: ReconRow }>(target === null ? null : `/api/runs/${run.id}/rows/${target}`);
  const rows = records?.data?.rows ?? [];
  const row = rows.find(item => item.index === selected)
    ?? (anchored?.data?.row.index === selected ? anchored?.data?.row : undefined)
    ?? rows.find(item => item.flags.length > 0) ?? rows[0];
  const breaks = run.report.breaks[period === "prior" ? "prior" : "current"];
  return <>
    <div className="recon-summaries surface">
      <div><span>{period === "prior" ? "Prior" : "Current"} signed variance</span><strong><NumberCell value={breaks.signedUsd} signed/></strong></div>
      <div><span>{period === "prior" ? "Prior" : "Current"} gross break</span><strong><NumberCell value={breaks.grossUsd}/></strong></div>
      <div><span>Matched-pair tolerance</span><strong>${run.report.toleranceUsd}</strong></div>
      <p>Amounts in USD millions unless labeled. Variance excludes unmatched and quarantined records.</p>
    </div>
    <details className="surface source-ledger">
      <summary>Source totals and exclusions</summary>
      <div className="table-wrap" tabIndex={0} role="region" aria-label="Source totals">
        <table><thead><tr><th>Feed</th><th className="numeric">Reported USD M</th><th className="numeric">Eligible USD M</th>
          <th className="numeric">Known excluded USD M</th><th className="numeric">Excluded amount unknown</th></tr></thead>
          <tbody>{Object.entries(run.report.feeds).filter(([slot]) => period === "all" || slot.startsWith(period)).map(([slot, feed]) =>
            <tr key={slot}><th scope="row">{feedNames[slot]}</th><td className="numeric"><NumberCell value={feed.reportedUsd}/></td>
              <td className="numeric"><NumberCell value={feed.eligibleUsd}/></td><td className="numeric"><NumberCell value={feed.excludedReportedUsd}/></td>
              <td className="numeric">{feed.unknownExcludedRows} rows</td></tr>)}</tbody>
        </table>
      </div>
    </details>
    {run.report.feedIssues.length > 0 && <div className="surface panel feed-alerts">
      <h2>Feed exceptions</h2>
      {run.report.feedIssues.map(feed => <p key={feed.feed}><strong>{feedNames[feed.feed]}</strong> · {niceDate(feed.asOf)} · {feed.flags.map(flag => session.flagLabels[flag]).join(", ")}</p>)}
    </div>}
    <div className="recon-grid">
      <section className="surface panel ledger" aria-label="Reconciliation ledger">
        <div className="panel-heading"><div><h2>Facility ledger</h2><p>Source-reported values in USD millions</p></div><Icon name="reconcile"/></div>
        <div className="filters">
          <label><span>Period</span><select value={period} onChange={event => { setPeriod(event.target.value); setOffset(0); setSelected(null); }}>
            <option value="current">Current</option><option value="prior">Prior</option><option value="all">Both dates</option>
          </select></label>
          <label><span>Status</span><select value={state} onChange={event => { setState(event.target.value); setOffset(0); setSelected(null); }}>
            <option value="all">All statuses</option><option value="exceptions">Exceptions</option><option value="matched">Matched</option>
            <option value="quarantined">Quarantined</option><option value="unmatched">Unmatched</option><option value="break">Variance</option>
          </select></label>
          <label className="search"><span>Search facility or record</span><input value={search} maxLength={80} placeholder="Facility or record"
            onChange={event => { setSearch(event.target.value); setOffset(0); setSelected(null); }}/></label>
        </div>
        {!records?.data ? <RequestState error={records?.error} retry={() => retry(again + 1)}/> : rows.length === 0
          ? <p className="inline-note">No facilities match these filters.</p>
          : <div className="table-wrap" tabIndex={0} role="region" aria-label="Scrollable table"><table>
            <thead><tr><th>Facility</th><th className="numeric">Lending</th><th className="numeric">Risk</th><th>Control</th></tr></thead>
            <tbody>{rows.map(item => <tr key={item.index} className={row?.index === item.index ? "selected" : ""}>
              <th scope="row"><button className="row-button" aria-pressed={row?.index === item.index}
                onClick={() => {
                  setSelected(item.index);
                  if (window.matchMedia("(max-width: 1080px)").matches) {
                    panel.current?.focus({ preventScroll: true });
                    panel.current?.scrollIntoView({ block: "start" });
                  }
                }}>{item.facility ? `Facility ${item.facility}` : "Unmapped row"}</button>
                <small>{period === "all" ? niceDate(item.asOf) : item.group ?? "Group unavailable"}</small></th>
              <td className="numeric">{reported(item.lending, item.lendingCount)}</td><td className="numeric">{reported(item.risk, item.riskCount)}</td>
              <td><Badge state={item.state}/>{item.flags[0] && <small>{session.flagLabels[item.flags[0]]}</small>}</td>
            </tr>)}</tbody>
          </table></div>}
        {records?.data && <div className="pagination">
          <span>{rows.length > 0 ? `${offset + 1}–${offset + rows.length} of ${records.data.total}` : "0 rows"}</span>
          <button className="button secondary small" disabled={offset === 0} onClick={() => setOffset(offset - 25)}>Previous</button>
          <button className="button secondary small" disabled={offset + 25 >= records.data.total} onClick={() => setOffset(offset + 25)}>Next</button>
        </div>}
      </section>
      <EvidencePanel row={row} session={session} panel={panel}/>
    </div>
  </>;
}

export function Movements({ run, session }: { run: Run; session: Session }) {
  const { movement: m, limits } = run.report;
  const labels = { drawdowns: "Drawdowns", repayments: "Repayments", fx: "FX translation", residual: "Unmatched / residual" };
  const keys = Object.keys(labels) as (keyof typeof labels)[];
  return <>
    <div className="movement-grid">
      <section className="surface panel">
        <div className="panel-heading"><div><h2>Exposure bridge</h2><p>{niceDate(run.report.priorDate)} to {niceDate(run.report.asOf)} · USD M</p></div>
          <Badge state={run.report.validation}/></div>
        <dl className="bridge">
          <div><dt>Prior exposure</dt><dd><NumberCell value={m.priorUsd}/></dd></div>
          {keys.map(key => <div key={key}><dt>{labels[key]}</dt><dd><NumberCell value={m[key]} signed/></dd></div>)}
          <div><dt>Net movement</dt><dd><NumberCell value={m.changeUsd} signed/></dd></div>
          <div className="closing"><dt>Current exposure</dt><dd><NumberCell value={m.currentUsd}/></dd></div>
        </dl>
        <p className="inline-note">Drawdowns and repayments use prior FX. FX uses the closing balance. Unresolved or noncomparable movements remain in residual.</p>
      </section>
      <section className="surface panel policy">
        <div className="panel-heading"><div><h2>Limit assessment</h2><p>Effective policy limits · USD M</p></div><Icon name="warning"/></div>
        {limits.map(limit => <div className="limit-record" key={limit.group}>
          <div><strong>{limit.group === "PORTFOLIO" ? "Commercial portfolio" : limit.group}</strong><Badge state={limit.status}/></div>
          <dl><div><dt>Exposure</dt><dd><NumberCell value={limit.exposureUsd}/></dd></div>
            <div><dt>Limit</dt><dd><NumberCell value={limit.limitUsd}/></dd></div>
            <div><dt>Utilization</dt><dd>{limit.utilizationPercent ? `${limit.utilizationPercent}%` : "—"}</dd></div>
            <div><dt>Headroom</dt><dd><NumberCell value={limit.headroomUsd}/></dd></div>
            <div><dt>Breach amount</dt><dd><NumberCell value={limit.breachUsd}/></dd></div>
            <div><dt>Effective date</dt><dd>{limit.effectiveFrom ? niceDate(limit.effectiveFrom) : "—"}</dd></div></dl>
          {limit.flag && <p className="inline-note">{session.flagActions[limit.flag]}</p>}
        </div>)}
      </section>
    </div>
    <section className="surface panel drivers">
      <div className="panel-heading"><div><h2>Facility movement drivers</h2><p>Amounts in USD millions</p></div></div>
      {m.driverCount === 0 ? <p className="inline-note">{m.changeUsd === null ? "Both periods need eligible lending to compute the bridge." : "No facility movements."}</p>
        : <div className="table-wrap" tabIndex={0} role="region" aria-label="Scrollable table"><table>
          <thead><tr><th>Facility</th><th>Source lending records</th><th className="numeric">Drawdown</th><th className="numeric">Repayment</th>
            <th className="numeric">FX</th><th className="numeric">Residual</th><th className="numeric">Net change</th></tr></thead>
          <tbody>{m.drivers.map(driver => <tr key={driver.facility}>
            <th scope="row">Facility {driver.facility}<small>{driver.group}</small></th>
            <td className="mono">{driver.priorRecordId ?? "—"} → {driver.currentRecordId ?? "—"}</td>
            {keys.map(key => <td key={key} className="numeric"><NumberCell value={driver[key]} signed/></td>)}
            <td className="numeric"><NumberCell value={driver.changeUsd} signed/></td>
          </tr>)}</tbody>
        </table></div>}
      {m.driverCount > m.drivers.length && <p className="inline-note">Showing {m.drivers.length} of {m.driverCount} drivers. The workbook contains every row.</p>}
    </section>
  </>;
}
