"""Effective-dated rate and limit references."""
from bisect import bisect_right
from collections import defaultdict
from datetime import date

from .contracts import BASE, CODE, CURRENCIES, PORTFOLIO, RATE_SCALE, InputError, day, fixed


class EffectiveTable:
    def __init__(self, entries):
        self.tables = {}
        for key, records in entries.items():
            dates = sorted(records)
            self.tables[key] = (dates, [records[stamp] for stamp in dates])

    def lookup(self, key, as_of: date):
        dates, values = self.tables.get(key, ([], []))
        index = bisect_right(dates, as_of) - 1
        return (dates[index], values[index]) if index >= 0 else (None, None)


class Reference:
    def __init__(self, rows):
        rates, limits = defaultdict(dict), defaultdict(dict)
        self.mapping = {}
        for line, row in rows["fx"]:
            currency = row["currency"]
            stamp = day(row["effective_from"])
            rate = fixed(row["usd_per_unit"], 8)
            if (
                currency not in CURRENCIES or stamp is None or not rate
                or (currency == BASE and rate != RATE_SCALE)
                or stamp in rates[currency]
            ):
                raise InputError(f"Invalid or duplicate FX reference at line {line}.")
            rates[currency][stamp] = rate
        for line, row in rows["mapping"]:
            source = row["source"]
            values = tuple(row[name] for name in ("source_scope", "source_facility_id", "scope", "facility_id", "group_id"))
            key = (source, *values[:2])
            if (
                source not in {"lending", "risk"} or not all(map(CODE.fullmatch, values))
                or values[-1] == PORTFOLIO or key in self.mapping
            ):
                raise InputError(f"Invalid or duplicate facility mapping at line {line}.")
            self.mapping[key] = values[2:]
        for line, row in rows["limits"]:
            key = (row["scope"], row["group_id"])
            stamp = day(row["effective_from"])
            currency = row["currency"]
            amount = fixed(row["limit_amount"], 2, signed=True)
            if (
                not all(map(CODE.fullmatch, key)) or stamp is None
                or amount is None or not CODE.fullmatch(currency) or stamp in limits[key]
            ):
                raise InputError(f"Invalid or duplicate limit reference at line {line}.")
            limits[key][stamp] = (currency, amount)
        self.rates = EffectiveTable(rates)
        self.limits = EffectiveTable(limits)
