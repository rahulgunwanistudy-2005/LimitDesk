"""One-page risk pack, control workbook and exception CSV."""
import csv
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO, StringIO

from .positions import ACTIONS, LABELS
from .store import NotFound
from .workbook import Amount, Formula, workbook

MIME = {
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "csv": "text/csv; charset=utf-8",
}
LIMIT_LABELS = {
    "confirmed_breach": "Confirmed breach", "potential_breach": "Potential breach",
    "within_limit": "Within limit", "at_limit": "At limit", "inconclusive": "Inconclusive",
}


def export(run, kind):
    if kind not in MIME:
        raise NotFound("Export format does not exist.")
    output = {"pdf": pdf, "xlsx": xlsx, "csv": exception_csv}[kind](run)
    kind_suffix = "exceptions" if kind == "csv" else "control-pack"
    name = f"limitdesk-{run['report']['asOf']}-{run['id'][:10]}-{kind_suffix}.{kind}"
    return output, MIME[kind], name


def all_exceptions(report):
    for row in report["reconciliation"]:
        evidence = row["lending"] + row["risk"]
        records = ", ".join(p["original"]["record_id"] or f"{p['feed']} line {p['line']}" for p in evidence)
        for flag in row["flags"]:
            known = {
                "DUPLICATE_KEY": row["duplicateExcessRiskUsd"] or row["duplicateExcessLendingUsd"],
                "SOURCE_FX_MISMATCH": row["sourceFxEffectUsd"],
                "VARIANCE": row["signedUsd"],
            }.get(flag)
            yield (row["asOf"], row["scope"], row["facility"], flag, records, known)
    for feed in report["feedIssues"]:
        for flag in feed["flags"]:
            yield (feed["asOf"], report["scope"], None, flag, feed["feed"], None)
    for limit in report["limits"]:
        if limit["flag"]:
            yield (report["asOf"], limit["scope"], limit["group"], limit["flag"], "limits.csv", None)


def joined_inputs(report):
    return " | ".join(f"{entry['filename']} {entry['sha256']}" for entry in report["inputs"].values())


def neutral(value):
    text = "" if value is None else str(value)
    if text[:1] in {"=", "+", "-", "@", "\t", "\r", "\n"}:
        return "'" + text
    return text


def exception_csv(run):
    report = run["report"]
    handle = StringIO(newline="")
    writer = csv.writer(handle, lineterminator="\n")
    writer.writerow([
        "Run ID", "As of", "Dataset", "Units", "Controls", "Limit status", "Result digest", "Input SHA-256",
        "Business date", "Scope", "Facility or group", "Flag", "Source records", "Known impact USD", "Corrective action",
    ])
    common = [run["id"], report["asOf"], report["dataset"], "USD", report["validation"],
              report["limits"][0]["status"], report["resultDigest"], joined_inputs(report)]
    entries = list(all_exceptions(report))
    if not entries:
        writer.writerow([*common, report["asOf"], report["scope"], "", "NO_OPEN_EXCEPTIONS", "", "", ""])
    for stamp, scope, facility, flag, records, known in entries:
        writer.writerow([*common, stamp, neutral(scope), neutral(facility), flag, neutral(records), known, ACTIONS[flag]])
    return handle.getvalue().encode("utf-8-sig")


def workbook_sources(report):
    rows = []
    for rec in report["reconciliation"]:
        for source in rec["lending"] + rec["risk"]:
            orig = source["original"]
            rows.append([
                source["feed"], source["line"], orig["record_id"], orig["as_of"], orig["generated_at"],
                orig["source_scope"], orig["source_facility_id"], rec["facility"], source["group"], orig["currency"],
                orig["principal"], orig["reported_fx"], orig["reported_fx_date"], orig["reported_usd"],
                Amount(source["trustedRate"], 4), source["trustedDate"], Amount(source["normalizedUsd"]),
                Amount(source["normalizedUsd"] if not source["flags"] else None), " | ".join(source["flags"]),
            ])
    return rows


def xlsx(run):
    r = run["report"]
    m, limit = r["movement"], r["limits"][0]
    source_rows = workbook_sources(r)
    source_end = max(len(source_rows) + 1, 2)
    driver_end = max(len(m["drivers"]) + 1, 2)
    large_amount = any(
        isinstance(row[17], Amount) and row[17].text and row[17].numeric() is None for row in source_rows
    ) or any(Amount(v).text and Amount(v).numeric() is None for v in (
        m["priorUsd"], m["currentUsd"], m["changeUsd"], limit["limitUsd"], limit["headroomUsd"],
    ))
    summary = [
        ["Run ID", run["id"], None], ["As of", r["asOf"], None], ["Prior date", r["priorDate"], None],
        ["Dataset", r["dataset"], None], ["Units", "USD; utilization shown as %", None],
        ["Controls", r["validation"], None], ["Limit status", LIMIT_LABELS[limit["status"]], None],
        ["Result digest", r["resultDigest"], None], ["Rules", r["rulesVersion"], None],
        ["Input evidence", "See Inputs for complete SHA-256 fingerprints.", None],
        ["Workbook formula mode", "Exact engine strings only above Excel precision" if large_amount else "Excel formula rollups", None],
    ]
    def value_row(name, value, expression):
        return [name, value, Formula(expression, value) if not large_amount and value is not None else None]
    for label, field, slot in (("Prior eligible lending", "priorUsd", "prior_lending"),
                               ("Current eligible lending", "currentUsd", "current_lending")):
        summary.append(value_row(label, m[field],
            f'ROUND(SUMIF(Sources!A2:A{source_end},"{slot}",Sources!R2:R{source_end}),2)'))
    summary.extend([
        value_row("Net movement", m["changeUsd"], f"ROUND(SUM(Movement!E2:E{driver_end}),2)"),
        ["Policy limit", limit["limitUsd"], Amount(limit["limitUsd"])],
        value_row("Headroom", limit["headroomUsd"], "ROUND(C16-C14,2)"),
    ])
    pct = limit["utilizationPercent"]
    summary.append(["Utilization (%)", pct,
                    Formula("IF(C16>0,ROUND(C14/C16,4),NA())", str(Decimal(pct) / 100), True)
                    if pct is not None and not large_amount else None])
    summary.append(value_row("Breach amount", limit["breachUsd"], "MAX(0,-C17)"))
    summary.append(["Latest review", run["decision"] or "Awaiting review", None])
    return workbook({
        "Summary": (["Measure", "Engine snapshot", "Workbook check"], summary, [29, 76, 27]),
        "Inputs": (["Input", "SHA-256", "Bytes", "Data rows"],
                   [[item["filename"], item["sha256"], item["bytes"], item["rows"]] for item in r["inputs"].values()],
                   [24, 72, 13, 13]),
        "Sources": (["Feed", "CSV line", "Record ID", "As of", "Generated UTC", "Source scope", "Source facility",
                     "Canonical facility", "Group", "Currency", "Native principal as read", "Source FX as read",
                     "Source FX date", "Reported USD as read", "Approved FX", "Approved date", "Normalized USD",
                     "Eligible USD", "Row flags"], source_rows,
                    [20, 10, 17, 14, 24, 18, 17, 17, 16, 12, 24, 18, 17, 23, 17, 16, 19, 19, 48]),
        "Reconciliation": (["As of", "Scope", "Facility", "Group", "State", "Flags", "Lending record IDs",
                            "Risk record IDs", "Signed USD", "Gross USD", "Risk duplicate excess USD", "FX effect USD"],
                           [[row["asOf"], row["scope"], row["facility"], row["group"], row["state"],
                             " | ".join(row["flags"]),
                             ", ".join(p["original"]["record_id"] for p in row["lending"])[:32767],
                             ", ".join(p["original"]["record_id"] for p in row["risk"])[:32767],
                             Amount(row["signedUsd"]), Amount(row["grossUsd"]), Amount(row["duplicateExcessRiskUsd"]),
                             Amount(row["sourceFxEffectUsd"])] for row in r["reconciliation"]],
                           [14, 18, 17, 17, 18, 54, 25, 25, 19, 19, 25, 21]),
        "Limits": (["Scope", "Group", "Effective date", "Currency", "Exposure USD", "Limit USD", "Headroom USD",
                    "Utilization %", "Breach USD", "Status", "Flag"],
                   [[row["scope"], row["group"], row["effectiveFrom"], row["currency"], Amount(row["exposureUsd"]),
                     Amount(row["limitUsd"]), Amount(row["headroomUsd"]), Amount(row["utilizationPercent"]),
                     Amount(row["breachUsd"]), LIMIT_LABELS[row["status"]], row["flag"]] for row in r["limits"]],
                   [17, 18, 16, 13, 20, 20, 20, 18, 19, 24, 21]),
        "Movement": (["Facility", "Group", "Prior lending ID", "Current lending ID", "Change USD", "Drawdowns USD",
                      "Repayments USD", "FX USD", "Residual USD"],
                     [[row["facility"], row["group"], row["priorRecordId"], row["currentRecordId"],
                       *[Amount(row[name]) for name in ("changeUsd", "drawdowns", "repayments", "fx", "residual")]]
                      for row in m["drivers"]], [16, 18, 21, 21, 19, 19, 19, 19, 19]),
        "Exceptions": (["As of", "Scope", "Facility or group", "Flag", "Source records", "Known impact USD", "Action"],
                       [[stamp, scope, facility, flag, records[:32767], Amount(known), ACTIONS[flag]]
                        for stamp, scope, facility, flag, records, known in all_exceptions(r)],
                       [14, 17, 20, 28, 35, 25, 70]),
        "Review": (["Sequence", "Time UTC", "Demo role", "Action", "Note"],
                   [[e["sequence"], e["created_at"], e["role"], e["kind"], e["note"]] for e in run["events"]],
                   [12, 30, 21, 23, 85]),
    })


def millions(value):
    if value is None:
        return "Unavailable"
    return f"{(Decimal(value) / 1_000_000).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):,.2f}"


def pdf(run):
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.pdfgen import canvas

    result = BytesIO()
    drawing = canvas.Canvas(result, pagesize=A4, invariant=True)
    page_width, height = A4
    right = page_width - 42
    drawing.setTitle(f"LimitDesk control pack {run['report']['asOf']}")
    drawing.setAuthor("Rahul Gunwani")
    drawing.setCreator("LimitDesk")
    r = run["report"]
    limit, m = r["limits"][0], r["movement"]
    ink, green, muted, rule = "#202622", "#205949", "#52635b", "#bec8bd"

    def text(label, x, y, *, size=10, color=ink, strong=False, align_right=False, max_width=None):
        font = "Helvetica-Bold" if strong else "Helvetica"
        label = str(label).encode("cp1252", errors="replace").decode("cp1252")
        if max_width and stringWidth(label, font, size) > max_width:
            while label and stringWidth(label + "...", font, size) > max_width:
                label = label[:-1]
            label += "..."
        drawing.setFont(font, size)
        drawing.setFillColor(HexColor(color))
        (drawing.drawRightString if align_right else drawing.drawString)(x, y, label)

    def line(y):
        drawing.setStrokeColor(HexColor(rule))
        drawing.line(42, y, right, y)

    text("LIMITDESK  /  DAILY CREDIT EXPOSURE", 42, height - 50, size=10, strong=True, color=green)
    text("Daily control pack", 42, 753, size=29, strong=True)
    text(f"As of {r['asOf']}  |  {r['scope']}  |  USD millions  |  Synthetic portfolio", 42, 729, color=muted)
    text(f"Run {run['id']}  |  Input contract {r['contractVersion']}  |  {r['rulesVersion']}", 42, 712, color=muted, size=8)
    line(696)
    status = LIMIT_LABELS[limit["status"]]
    state = r["validation"].title()
    text(status, 42, 667, size=21, strong=True,
         color="#9c3429" if limit["status"] == "confirmed_breach" else "#805218" if limit["status"] == "potential_breach" else green)
    text(f"{state} controls  |  {r['exceptionCount']} data exceptions  |  {run['decision'] or 'Awaiting demo review'}", 42, 647, color=muted)
    cols = (42, 170, 298, 426)
    utilization = f"{limit['utilizationPercent']}%" if limit["utilizationPercent"] else "Unavailable"
    for x, (name, value) in zip(cols, (
        ("Eligible exposure", millions(limit["exposureUsd"])), ("Policy limit", millions(limit["limitUsd"])),
        ("Utilization", utilization), ("Headroom", millions(limit["headroomUsd"])),
    )):
        text(name, x, 616, color=muted, size=9)
        text(value, x, 594, size=16, strong=True, max_width=123)
    line(580)
    breach = millions(limit["breachUsd"])
    text(f"Breach amount  {breach}", 42, 562, size=10, strong=True)
    text(f"Effective limit  {limit['effectiveFrom'] or 'Unavailable'}", right, 562, size=9, align_right=True, color=muted)
    text("Source reconciliation", 42, 534, size=13, strong=True)
    for i, (name, feed) in enumerate((("Lending", r["feeds"]["current_lending"]), ("Risk reporting", r["feeds"]["current_risk"]))):
        y = 512 - 18 * i
        reported = f"{millions(feed['reportedUsd'])} reported"
        if feed["unknownReportedRows"]:
            reported += f" + {feed['unknownReportedRows']} unknown"
        text(name, 42, y, size=9, strong=True)
        text(reported, 142, y, size=9, max_width=240)
        text(feed["state"].replace("_", " ").title(), right, y, size=9, color=muted, align_right=True)
    text("Movement bridge", 42, 466, size=13, strong=True)
    for i, (label, key) in enumerate((("Prior exposure", "priorUsd"), ("Drawdowns", "drawdowns"),
                                      ("Repayments", "repayments"), ("FX", "fx"), ("Residual", "residual"),
                                      ("Net movement", "changeUsd"), ("Current exposure", "currentUsd"))):
        y = 445 - 17 * i
        text(label, 42, y, size=9, strong=i in {5, 6})
        text(millions(m[key]), right, y, size=9, strong=i in {5, 6}, align_right=True)
    line(327)
    text("Control actions", 42, 307, size=13, strong=True)
    grouped = {}
    for stamp, _, facility, flag, records, _ in all_exceptions(r):
        grouped.setdefault((stamp, facility, records), []).append(flag)
    if not grouped:
        action = ("Escalate the confirmed breach to the credit risk owner and record the decision."
                  if limit["status"] == "confirmed_breach"
                  else "Record the limit outcome in the run history.")
        text(action, 42, 286, size=9)
    for i, ((_, facility, _), flags) in enumerate(list(grouped.items())[:3]):
        y = 287 - 21 * i
        label = " / ".join(LABELS[flag] for flag in flags)
        text(f"{facility or 'Feed'}   {label}", 42, y, size=8, strong=True, max_width=right - 42)
        text(ACTIONS[flags[0]], 42, y - 10, size=7, color=muted, max_width=right - 42)
    if len(grouped) > 3:
        text(f"{len(grouped) - 3} additional entries in the exception CSV.", 42, 220, size=8, color=muted)
    line(207)
    text("Input provenance", 42, 187, size=12, strong=True)
    for i, (slot, provenance) in enumerate(r["inputs"].items()):
        text(f"{provenance['filename']}  /  {provenance['rows']} rows", 42, 169 - 13 * i, size=8)
        text(provenance["sha256"][:24], 260, 169 - 13 * i, size=8, color=muted)
    text(f"Result digest  {r['resultDigest']}", 42, 66, size=8, color=muted)
    line(54)
    text("Source hashes abbreviated here. Complete evidence is available in the workbook and run history.", 42, 37,
         size=7, color=muted)
    text("1 / 1", right, 37, size=7, color=muted, align_right=True)
    drawing.showPage()
    drawing.save()
    return result.getvalue()
