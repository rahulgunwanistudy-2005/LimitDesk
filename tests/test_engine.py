import json
from decimal import Decimal

import pytest

from limitdesk.contracts import Dates, InputError, convert
from limitdesk.demo import DEMO_DATES, GOLDEN
from limitdesk.engine import calculate

from conftest import edit


def flags(report):
    return {flag for row in report["reconciliation"] + report["feedIssues"] for flag in row["flags"]}


def test_hand_checked_golden(raw_files, clean_result):
    expected = json.loads((GOLDEN / "expected.json").read_text())
    raw = calculate(raw_files, DEMO_DATES)
    assert raw["validation"] == "provisional"
    assert raw["limits"][0]["status"] == expected["initialLimitStatus"]
    assert raw["feeds"]["current_risk"]["reportedUsd"] == expected["initialRiskReported"]
    assert flags(raw) == set(expected["initialFlags"])
    related = {row["facility"]: row for row in raw["reconciliation"] if row["asOf"] == raw["asOf"]}
    assert related["C"]["duplicateExcessRiskUsd"] == expected["duplicateExcess"]
    assert related["D"]["sourceFxEffectUsd"] == expected["fxOverstatement"]
    assert related["D"]["risk"][0]["original"]["reported_fx"] == "1.40"
    assert related["D"]["risk"][0]["trustedRate"] == "1.25000000"
    assert raw["feeds"]["current_risk"]["excludedReportedUsd"] == "68000000.00"
    report = clean_result
    assert report["validation"] == "validated"
    assert report["exceptionCount"] == 0
    assert report["feeds"]["current_risk"]["reportedUsd"] == expected["correctedRiskReported"]
    movement = report["movement"]
    limit = report["limits"][0]
    for key, expected_key in (("priorUsd", "prior"), ("currentUsd", "current"), ("changeUsd", "movement"),
                              ("drawdowns", "drawdowns"), ("repayments", "repayments"), ("fx", "fx"),
                              ("residual", "residual")):
        assert movement[key] == expected[expected_key]
    for key, expected_key in (("limitUsd", "limit"), ("headroomUsd", "headroom"), ("breachUsd", "breach"),
                              ("utilizationPercent", "utilizationPercent"), ("status", "correctedLimitStatus")):
        assert limit[key] == expected[expected_key]
    assert raw["resultDigest"] != report["resultDigest"]


@pytest.mark.parametrize(("slot", "removed", "wanted"), [
    ("current_lending", 0, "RISK_ONLY"),
    ("current_risk", 0, "LENDING_ONLY"),
    ("prior_lending", 1, "RISK_ONLY"),
])
def test_unmatched_both_directions(clean_files, slot, removed, wanted):
    report = calculate(edit(clean_files, slot, lambda rows: rows[:removed] + rows[removed + 1:]), DEMO_DATES)
    assert flags(report) == {wanted}
    bridge = report["movement"]
    assert sum(Decimal(bridge[key]) for key in ("drawdowns", "repayments", "fx", "residual")) == Decimal(bridge["changeUsd"])


def test_offsetting_breaks_and_tolerance(clean_files):
    def offset(rows):
        rows[0][6] = rows[0][9] = "50000200.00"
        rows[1][6] = rows[1][9] = "9999800.00"
        return rows
    report = calculate(edit(clean_files, "current_risk", offset), DEMO_DATES)
    assert flags(report) == {"VARIANCE"}
    assert report["breaks"]["current"] == {"signedUsd": "0.00", "grossUsd": "400.00"}
    def tolerance(rows):
        rows[0][6] = rows[0][9] = "50000001.00"
        return rows
    report = calculate(edit(clean_files, "current_risk", tolerance), DEMO_DATES)
    assert not flags(report)
    assert report["breaks"]["current"] == {"signedUsd": "1.00", "grossUsd": "0.00"}


@pytest.mark.parametrize(("field", "value", "wanted"), [
    (4, "", {"NULL_KEY", "LENDING_ONLY"}),
    (5, "ZZZ", {"UNSUPPORTED_CURRENCY"}),
    (9, "", {"INVALID_AMOUNT"}),
    (0, "", {"INVALID_RECORD_ID"}),
    (1, "2026-12-05", {"AS_OF_MISMATCH"}),
    (8, "2026-12-02", {"SOURCE_FX_STALE"}),
    (9, "50000001.00", {"SOURCE_REPORT_MATH"}),
])
def test_bad_rows_remain_inspectable(clean_files, field, value, wanted):
    def replace(rows):
        rows[0][field] = value
        return rows
    report = calculate(edit(clean_files, "current_risk", replace), DEMO_DATES)
    assert flags(report) == wanted
    assert report["validation"] == "provisional"
    assert any(row["state"] == "quarantined" for row in report["reconciliation"])
    if field == 9 and value == "":
        assert report["feeds"]["current_risk"]["unknownExcludedRows"] == 1


def test_duplicate_identifier_and_asymmetric_duplicate(clean_files):
    def duplicate(rows):
        rows[1][0] = rows[0][0]
        return rows
    first = calculate(edit(clean_files, "current_risk", duplicate), DEMO_DATES)
    assert flags(first) == {"DUPLICATE_RECORD_ID"}
    def add(rows):
        copy = rows[0][:]
        copy[0] = "OTHER-COPY"
        copy[6] = copy[9] = "51000000.00"
        return [*rows, copy]
    second = calculate(edit(clean_files, "current_risk", add), DEMO_DATES)
    collision = next(row for row in second["reconciliation"] if "DUPLICATE_KEY" in row["flags"])
    assert len(collision["risk"]) == 2
    assert collision["duplicateExcessRiskUsd"] is None
    assert collision["signedUsd"] is None


def test_reference_fx_missing_expired_and_date_boundary(clean_files):
    missing = calculate(edit(clean_files, "fx", lambda rows: [row for row in rows if row[0] == "USD"]), DEMO_DATES)
    assert flags(missing) == {"MISSING_REFERENCE_FX"}
    def expired_rates(rows):
        for row in rows:
            if row[0] == "EUR":
                row[1] = "2026-11-29" if row[2] == "1.00000000" else "2026-11-30"
        return rows
    expired = calculate(edit(clean_files, "fx", expired_rates), DEMO_DATES)
    assert "REFERENCE_FX_STALE" in flags(expired)
    assert expired["reconciliation"][-1]["risk"][0]["normalizedUsd"] is None
    def future_rate(rows):
        return [*rows, ["EUR", "2026-12-05", "1.60"]]
    adjusted = calculate(edit(clean_files, "fx", future_rate), DEMO_DATES)
    assert not flags(adjusted)
    assert adjusted["reconciliation"][-1]["risk"][0]["trustedDate"] == "2026-12-04"


def test_scope_and_pair_group_controls(clean_files):
    def out_of_scope(rows):
        rows[4][3] = "OTHER"
        rows[5][5] = "WRONG-GROUP"
        return rows
    report = calculate(edit(clean_files, "mapping", out_of_scope), DEMO_DATES)
    assert flags(report) == {"SCOPE_MISMATCH", "LENDING_ONLY", "PAIR_INCONSISTENT"}


def test_distinct_missing_empty_and_late_feeds(clean_files):
    missing = clean_files.copy()
    del missing["current_lending"]
    report = calculate(missing, DEMO_DATES)
    assert report["feeds"]["current_lending"]["state"] == "missing"
    assert report["movement"]["changeUsd"] is None
    assert report["limits"][0]["exposureUsd"] is None
    assert "MISSING_FEED" in flags(report)
    empty = calculate(edit(clean_files, "current_risk", lambda _: []), DEMO_DATES)
    assert empty["feeds"]["current_risk"]["state"] == "empty"
    assert "EMPTY_FEED" in flags(empty)
    def timing(rows, stamp):
        for row in rows:
            row[2] = stamp
        return rows
    boundary = calculate(edit(clean_files, "current_risk", lambda rows: timing(rows, "2026-12-04T18:00:00Z")), DEMO_DATES)
    assert boundary["validation"] == "validated"
    late = calculate(edit(clean_files, "current_risk", lambda rows: timing(rows, "2026-12-04T18:00:01Z")), DEMO_DATES)
    assert flags(late) == {"LATE_FEED"}
    assert late["limits"][0]["status"] == "potential_breach"


@pytest.mark.parametrize(("amount", "status"), [
    ("105000000.00", "at_limit"), ("105000000.01", "within_limit"),
    ("104999999.99", "confirmed_breach"), ("0.00", "inconclusive"), ("-1.00", "inconclusive"),
])
def test_limit_is_cents_exact(clean_files, amount, status):
    def policy(rows):
        return [*rows, ["COMMERCIAL", "PORTFOLIO", "2026-12-04", "USD", amount],
                ["COMMERCIAL", "PORTFOLIO", "2026-12-05", "USD", "50.00"]]
    limit = calculate(edit(clean_files, "limits", policy), DEMO_DATES)["limits"][0]
    assert limit["status"] == status
    assert limit["effectiveFrom"] == "2026-12-04"
    assert limit["limitUsd"] == amount


def test_missing_limit_and_invalid_currency(clean_files):
    blank = calculate(edit(clean_files, "limits", lambda _: []), DEMO_DATES)["limits"][0]
    assert (blank["flag"], blank["status"], blank["headroomUsd"]) == ("LIMIT_MISSING", "inconclusive", None)
    bad = calculate(edit(clean_files, "limits", lambda _: [["COMMERCIAL", "PORTFOLIO", "2026-12-04", "EUR", "105"]]),
                    DEMO_DATES)["limits"][0]
    assert (bad["flag"], bad["currency"], bad["limitUsd"]) == ("LIMIT_INVALID", "EUR", None)


def test_permutation_ignores_row_order_but_preserves_raw_hash(clean_files, clean_result):
    reversed_files = clean_files
    for slot in clean_files:
        reversed_files = edit(reversed_files, slot, lambda rows: rows[::-1])
    result = calculate(reversed_files, DEMO_DATES)
    assert result["resultDigest"] == clean_result["resultDigest"]
    assert result["inputs"]["current_risk"]["sha256"] != clean_result["inputs"]["current_risk"]["sha256"]
    assert result["movement"] == clean_result["movement"]


def test_rounding_and_interaction(clean_files):
    def increase(rows):
        rows[3][6], rows[3][9] = "22000000.00", "27500000.00"
        return rows
    report = calculate(edit(edit(clean_files, "current_risk", increase), "current_lending", increase), DEMO_DATES)
    assert (report["movement"]["drawdowns"], report["movement"]["fx"]) == ("12000000.00", "5500000.00")
    assert convert(1, 50_000_000) == 1
    assert convert(-1, 50_000_000) == -1


def test_bad_transport_and_reference_input(clean_files):
    with pytest.raises(InputError, match="headers"):
        calculate({**clean_files, "current_lending": b"wrong,header\n"}, DEMO_DATES)
    with pytest.raises(InputError, match="UTF-8"):
        calculate({**clean_files, "current_lending": b"\xff"}, DEMO_DATES)
    with pytest.raises(InputError, match="duplicate"):
        calculate(edit(clean_files, "fx", lambda rows: [*rows, rows[0]]), DEMO_DATES)
    with pytest.raises(InputError, match="prior"):
        Dates.parse("2026-12-04", "2026-12-03")
