"""Synthetic source files used by the CLI, API and walkthrough."""
from pathlib import Path

from .contracts import HEADERS, Dates

GOLDEN = Path(__file__).resolve().parent.parent / "fixtures" / "golden"
DEMO_DATES = Dates.parse("2026-12-03", "2026-12-04")


def read_folder(folder):
    root = Path(folder)
    return {
        slot: path.read_bytes()
        for slot in HEADERS
        if (path := root / f"{slot}.csv").is_file()
    }


def seed(store):
    original, _ = store.publish(read_folder(GOLDEN), DEMO_DATES)
    corrected, _ = store.publish(
        read_folder(GOLDEN / "correction"), DEMO_DATES, original,
        "Removed duplicate R-C-035 and regenerated R-C-044 using the effective 1.25000000 EUR rate.",
    )
    return {"original": original, "corrected": corrected}
