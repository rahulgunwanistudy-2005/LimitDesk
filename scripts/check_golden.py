"""Independent raw-row arithmetic for the hand-checked acceptance case."""
import csv
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

GOLDEN = Path(__file__).resolve().parent.parent / "fixtures" / "golden"


def read(name):
    with (GOLDEN / name).open(newline="") as file:
        return list(csv.DictReader(file))


def main():
    expected = json.loads((GOLDEN / "expected.json").read_text())
    before, lending, risk, fixed = (
        read(file) for file in ("prior_lending.csv", "current_lending.csv", "current_risk.csv", "correction/current_risk.csv")
    )
    prior = sum(Decimal(row["reported_usd"]) for row in before)
    raw = sum(Decimal(row["reported_usd"]) for row in risk)
    current = sum(Decimal(row["reported_usd"]) for row in lending)
    corrected = sum(Decimal(row["reported_usd"]) for row in fixed)
    present = {row["record_id"] for row in fixed}
    removed = [row for row in risk if row["record_id"] not in present]
    duplicates = Counter(row["source_facility_id"] for row in risk)
    assert len(removed) == 1 and duplicates[removed[0]["source_facility_id"]] == 2
    rates = read("fx.csv")
    limits = read("limits.csv")
    previous_rows = {row["source_facility_id"]: row for row in before}
    drivers = {"drawdowns": Decimal(0), "repayments": Decimal(0), "fx": Decimal(0)}
    for row in lending:
        old = previous_rows[row["source_facility_id"]]
        quantity = (Decimal(row["principal"]) - Decimal(old["principal"])) * Decimal(old["reported_fx"])
        drivers["drawdowns" if quantity > 0 else "repayments"] += quantity
        drivers["fx"] += Decimal(row["principal"]) * (Decimal(row["reported_fx"]) - Decimal(old["reported_fx"]))
    stale_risk = next(row for row in risk if row["currency"] == "EUR")
    latest = max((row for row in rates if row["currency"] == "EUR" and row["effective_from"] <= stale_risk["as_of"]),
                 key=lambda row: row["effective_from"])
    assert stale_risk["reported_fx_date"] < latest["effective_from"]
    assert Decimal(stale_risk["reported_fx"]) != Decimal(latest["usd_per_unit"])
    approved = Decimal(stale_risk["principal"]) * Decimal(latest["usd_per_unit"])
    limit = Decimal(limits[0]["limit_amount"])
    observed = {
        "prior": prior, "initialRiskReported": raw, "current": current, "correctedRiskReported": corrected,
        "duplicateExcess": Decimal(removed[0]["reported_usd"]), "fxOverstatement": Decimal(stale_risk["reported_usd"]) - approved,
        "movement": current - prior, "limit": limit, "headroom": limit - current, "breach": max(0, current - limit),
        "utilizationPercent": current / limit * 100, **drivers,
    }
    assert all(amount == Decimal(expected[key]) for key, amount in observed.items())
    assert prior + sum(drivers.values()) == current == corrected
    assert raw - observed["duplicateExcess"] - observed["fxOverstatement"] == corrected
    print("Independent raw-row check passed.\n" + json.dumps({k: f"{v:.2f}" for k, v in observed.items()}, indent=2))


if __name__ == "__main__":
    main()
