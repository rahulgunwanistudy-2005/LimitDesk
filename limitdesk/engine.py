"""Deterministic reconciliation, movement attribution and limit assessment."""
from collections import defaultdict

from .contracts import (
    BASE, DATASET, PORTFOLIO, RULES, SCOPE, SLOTS, TOLERANCE_CENTS, VERSION,
    Dates, convert, digest, divide, input_rows, render, stable,
)
from .positions import validate_feed
from .reference import Reference


def source_summary(positions, freshness):
    reported = [p.reported for p in positions if p.reported is not None]
    excluded = [p for p in positions if p.flags]
    eligible = [p.normalized for p in positions if not p.flags]
    return {
        **freshness, "rows": len(positions), "excludedRows": len(excluded),
        "reportedUsd": render(sum(reported)) if reported else None,
        "unknownReportedRows": len(positions) - len(reported),
        "excludedReportedUsd": render(sum(p.reported for p in excluded if p.reported is not None)),
        "unknownExcludedRows": sum(p.reported is None for p in excluded),
        "eligibleUsd": render(sum(eligible)) if eligible else None,
    }


def duplicate_excess(rows):
    if len(rows) > 1 and "DUPLICATE_KEY" in rows[0].flags:
        values = {(p.raw["currency"], p.principal, p.reported, p.normalized) for p in rows}
        if len(values) == 1 and rows[0].reported is not None:
            return rows[0].reported * (len(rows) - 1)
    return None


def reconciliation_row(as_of, scope, facility, lending, risk):
    all_rows = lending + risk
    flags = {flag for p in all_rows for flag in p.flags}
    group_values = {p.target[2] for p in all_rows if p.target and p.target[0] == SCOPE}
    signed = None
    if facility is None or flags:
        state = "quarantined"
    elif not lending or not risk:
        flags.add("LENDING_ONLY" if lending else "RISK_ONLY")
        state = "unmatched"
    elif len(group_values) != 1 or lending[0].raw["currency"] != risk[0].raw["currency"]:
        flags.add("PAIR_INCONSISTENT")
        state = "quarantined"
    else:
        signed = risk[0].normalized - lending[0].normalized
        state = "matched"
        if abs(signed) > TOLERANCE_CENTS:
            flags.add("VARIANCE")
            state = "break"
    group = next(iter(group_values)) if len(group_values) == 1 else None
    fx_rows = [
        p for p in all_rows if p.flags & {"SOURCE_FX_STALE", "SOURCE_FX_MISMATCH"}
        and p.reported is not None and p.normalized is not None and "DUPLICATE_KEY" not in p.flags
    ]
    return {
        "asOf": str(as_of), "scope": scope, "facility": facility, "group": group,
        "state": state, "flags": sorted(flags), "signedUsd": render(signed),
        "grossUsd": render(abs(signed)) if state == "break" else None,
        "duplicateExcessLendingUsd": render(duplicate_excess(lending)),
        "duplicateExcessRiskUsd": render(duplicate_excess(risk)),
        "sourceFxEffectUsd": render(sum(p.reported - p.normalized for p in fx_rows)) if fx_rows else None,
        "lending": [p.evidence() for p in lending], "risk": [p.evidence() for p in risk],
    }, signed


def reconcile(as_of, lending, risk):
    keyed = defaultdict(lambda: ([], []))
    unkeyed = []
    for index, positions in enumerate((lending, risk)):
        for pos in positions:
            if pos.key:
                keyed[pos.key][index].append(pos)
            else:
                unkeyed.append(reconciliation_row(as_of, None, None, [pos] if index == 0 else [], [pos] if index else [])[0])
    rows = []
    signed_total = gross_total = 0
    for (scope, facility), (lending_rows, risk_rows) in sorted(keyed.items()):
        row, signed = reconciliation_row(as_of, scope, facility, lending_rows, risk_rows)
        rows.append(row)
        if signed is not None:
            signed_total += signed
            if row["state"] == "break":
                gross_total += abs(signed)
    return rows + unkeyed, {"signedUsd": render(signed_total), "grossUsd": render(gross_total)}


def lending_balance(positions):
    return {p.key: p for p in positions if not p.flags}


def movement(prior, current, prior_blocked, current_blocked):
    totals = dict.fromkeys(("drawdowns", "repayments", "fx", "residual"), 0)
    drivers = []
    for key in sorted(prior.keys() | current.keys()):
        before, after = prior.get(key), current.get(key)
        delta = (after.normalized if after else 0) - (before.normalized if before else 0)
        split = dict.fromkeys(totals, 0)
        comparable = (
            before and after and key not in prior_blocked and key not in current_blocked
            and before.raw["currency"] == after.raw["currency"] and before.target == after.target
        )
        if comparable:
            quantity = convert(after.principal - before.principal, before.trusted_rate)
            split["drawdowns" if quantity >= 0 else "repayments"] = quantity
            split["fx"] = delta - quantity
        else:
            split["residual"] = delta
        for name, value in split.items():
            totals[name] += value
        if delta or any(split.values()):
            drivers.append({
                "facility": key[1], "group": (after or before).target[2],
                "priorRecordId": before.raw["record_id"] if before else None,
                "currentRecordId": after.raw["record_id"] if after else None,
                "changeUsd": render(delta), **{name: render(value) for name, value in split.items()},
            })
    prior_total = sum(p.normalized for p in prior.values()) if prior else None
    current_total = sum(p.normalized for p in current.values()) if current else None
    if prior_total is None or current_total is None:
        return {"priorUsd": render(prior_total), "currentUsd": render(current_total), "changeUsd": None,
                **dict.fromkeys(totals), "drivers": []}
    change = current_total - prior_total
    assert sum(totals.values()) == change
    return {
        "priorUsd": render(prior_total), "currentUsd": render(current_total), "changeUsd": render(change),
        **{name: render(value) for name, value in totals.items()}, "drivers": drivers,
    }


def assess_limit(reference, current_date, group, exposure, validated):
    stamp, record = reference.limits.lookup((SCOPE, group), current_date)
    currency, limit = record if record else (None, None)
    flag = "LIMIT_MISSING" if record is None else "LIMIT_INVALID" if currency != BASE or limit <= 0 else None
    headroom = None if flag or exposure is None else limit - exposure
    usage = None if headroom is None else divide(exposure * 10000, limit)
    status = "inconclusive"
    if headroom is not None:
        if headroom < 0:
            status = "confirmed_breach" if validated else "potential_breach"
        elif validated:
            status = "at_limit" if headroom == 0 else "within_limit"
    return {
        "scope": SCOPE, "group": group, "currency": currency,
        "effectiveFrom": stamp.isoformat() if stamp else None, "limitUsd": render(limit) if currency == BASE else None,
        "referenceAmount": render(limit), "exposureUsd": render(exposure), "headroomUsd": render(headroom),
        "utilizationPercent": render(usage), "breachUsd": render(max(0, -headroom)) if headroom is not None else None,
        "status": status, "flag": flag,
    }


def calculate(files: dict[str, bytes], dates: Dates) -> dict:
    parsed = input_rows(files)
    reference = Reference(parsed)
    feeds, positions, feed_issues = {}, {}, []
    for slot in SLOTS:
        raw_rows = parsed.get(slot)
        rows, freshness, flags = validate_feed(slot, raw_rows, dates.for_slot(slot), reference)
        positions[slot] = rows
        feeds[slot] = source_summary(rows, freshness)
        if flags:
            feed_issues.append({"feed": slot, "asOf": str(dates.for_slot(slot)), "flags": flags})

    prior_rows, prior_breaks = reconcile(dates.prior, positions["prior_lending"], positions["prior_risk"])
    current_rows, current_breaks = reconcile(dates.current, positions["current_lending"], positions["current_risk"])
    rows = prior_rows + current_rows
    exception_count = len(feed_issues) + sum(bool(row["flags"]) for row in rows)
    validated = exception_count == 0
    prior = lending_balance(positions["prior_lending"])
    current = lending_balance(positions["current_lending"])
    prior_blocked = {(row["scope"], row["facility"]) for row in prior_rows if row["flags"]}
    current_blocked = {(row["scope"], row["facility"]) for row in current_rows if row["flags"]}
    bridge = movement(prior, current, prior_blocked, current_blocked)
    group_balances = defaultdict(int)
    for pos in current.values():
        group_balances[pos.target[2]] += pos.normalized
    exposure = sum(group_balances.values()) if current else None
    limits = [assess_limit(reference, dates.current, PORTFOLIO, exposure, validated)]
    groups = sorted(group for scope, group in reference.limits.tables if group != PORTFOLIO and scope == SCOPE)
    limits += [assess_limit(reference, dates.current, group, group_balances.get(group, 0 if validated else None) if current else None, validated)
               for group in groups]
    metadata = {
        "contractVersion": VERSION, "rulesVersion": RULES, "dataset": DATASET, "scope": SCOPE, "currency": BASE,
        "priorDate": str(dates.prior), "asOf": str(dates.current), "timezone": "UTC", "toleranceUsd": render(TOLERANCE_CENTS),
    }
    normalized = {slot: sorted(tuple(row.values()) for _, row in content) for slot, content in parsed.items()}
    return {
        **metadata, "resultDigest": digest(stable({"metadata": metadata, "inputs": normalized})),
        "validation": "validated" if validated else "provisional", "exceptionCount": exception_count,
        "inputs": {slot: {"filename": f"{slot}.csv", "sha256": digest(payload), "bytes": len(payload),
                          "rows": len(parsed[slot])} for slot, payload in sorted(files.items())},
        "feeds": feeds, "feedIssues": feed_issues, "breaks": {"prior": prior_breaks, "current": current_breaks},
        "reconciliation": rows, "movement": bridge, "limits": limits,
    }
