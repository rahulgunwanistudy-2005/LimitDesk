"""Version 1 input contract and canonical serialization."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

VERSION = "1.0"
RULES = "drawn-principal/1.0"
DATASET = "Synthetic portfolio"
BASE = "USD"
SCOPE = "COMMERCIAL"
PORTFOLIO = "PORTFOLIO"
RATE_SCALE = 100_000_000
TOLERANCE_CENTS = 100
MAX_FILE = 16 * 1024 * 1024
MAX_BUNDLE = 48 * 1024 * 1024
MAX_ROWS = 100_000
CURRENCIES = frozenset({"USD", "EUR", "GBP", "INR", "JPY"})
SLOTS = ("prior_lending", "prior_risk", "current_lending", "current_risk")
POSITION = (
    "record_id", "as_of", "generated_at", "source_scope", "source_facility_id",
    "currency", "principal", "reported_fx", "reported_fx_date", "reported_usd",
)
HEADERS = {
    **dict.fromkeys(SLOTS, POSITION),
    "fx": ("currency", "effective_from", "usd_per_unit"),
    "mapping": ("source", "source_scope", "source_facility_id", "scope", "facility_id", "group_id"),
    "limits": ("scope", "group_id", "effective_from", "currency", "limit_amount"),
}
CODE = re.compile(r"[A-Z0-9][A-Z0-9_/-]{0,39}\Z")


class InputError(ValueError):
    """The submitted bundle cannot be interpreted or stored."""


@dataclass(frozen=True)
class Dates:
    prior: date
    current: date

    @classmethod
    def parse(cls, prior: str, current: str) -> Dates:
        first, second = day(prior), day(current)
        if first is None or second is None or first >= second:
            raise InputError("Use YYYY-MM-DD dates with prior date before current date.")
        return cls(first, second)

    def for_slot(self, slot: str) -> date:
        return self.prior if slot.startswith("prior_") else self.current


def day(value: str) -> date | None:
    try:
        parsed = date.fromisoformat(value)
        return parsed if parsed.isoformat() == value else None
    except ValueError:
        return None


def timestamp(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.utcoffset() == timedelta(0) and "T" in value else None
    except ValueError:
        return None


def fixed(value: str, places: int, *, signed: bool = False) -> int | None:
    """Parse finite fixed point without rounding, locale, or exponent notation."""
    sign = "-?" if signed else ""
    if not re.fullmatch(rf"{sign}[0-9]{{1,12}}(?:\.[0-9]{{1,{places}}})?", value):
        return None
    whole, _, fraction = value.lstrip("-").partition(".")
    result = int(whole) * 10**places + int(fraction.ljust(places, "0"))
    return -result if value.startswith("-") else result


def render(value: int | None, places: int = 2) -> str | None:
    if value is None:
        return None
    unit = 10**places
    whole, fraction = divmod(abs(value), unit)
    return f"{'-' if value < 0 else ''}{whole}.{fraction:0{places}d}"


def divide(numerator: int, denominator: int) -> int:
    """Nearest integer with ties away from zero; the denominator is positive."""
    rounded = (abs(numerator) * 2 + denominator) // (2 * denominator)
    return -rounded if numerator < 0 else rounded


def convert(cents: int, rate: int) -> int:
    return divide(cents * rate, RATE_SCALE)


def stable(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def read_csv(slot: str, payload: bytes) -> list[tuple[int, dict[str, str]]]:
    if len(payload) > MAX_FILE:
        raise InputError(f"{slot}.csv exceeds the byte limit.")
    headers = HEADERS[slot]
    try:
        decoded = payload.decode("utf-8-sig")
        if any(ord(char) < 32 and char not in "\r\n\t" for char in decoded):
            raise InputError(f"{slot}.csv contains an unsupported control character.")
        reader = csv.reader(io.StringIO(decoded, newline=""), strict=True)
        if tuple(next(reader, [])) != headers:
            raise InputError(f"{slot}.csv has the wrong version 1 headers.")
        rows = []
        for cells in reader:
            if not cells:
                continue
            if len(cells) != len(headers) or any(len(cell) > 160 for cell in cells):
                raise InputError(f"{slot}.csv has invalid fields at line {reader.line_num}.")
            rows.append((reader.line_num, dict(zip(headers, (cell.strip() for cell in cells)))))
            if len(rows) > MAX_ROWS:
                raise InputError(f"{slot}.csv exceeds the row limit.")
        return rows
    except (UnicodeDecodeError, csv.Error) as exc:
        raise InputError(f"{slot}.csv must contain valid UTF-8 CSV.") from exc


def input_rows(files: dict[str, bytes]) -> dict[str, list[tuple[int, dict[str, str]]]]:
    if set(files) - set(HEADERS):
        raise InputError("The bundle contains an unsupported filename.")
    if sum(map(len, files.values())) > MAX_BUNDLE:
        raise InputError("The bundle exceeds the 48 MiB limit.")
    missing = set(HEADERS) - set(SLOTS) - set(files)
    if missing:
        raise InputError(f"Required reference files missing: {', '.join(sorted(missing))}.")
    return {slot: read_csv(slot, data) for slot, data in files.items()}
