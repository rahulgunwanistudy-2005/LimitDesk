"""Synthetic source files used by the CLI, API and walkthrough."""
from pathlib import Path

from .contracts import HEADERS, MAX_BUNDLE, MAX_FILE, Dates, InputError

GOLDEN = Path(__file__).resolve().parent.parent / "fixtures" / "golden"
DEMO_DATES = Dates.parse("2026-12-03", "2026-12-04")


def read_folder(folder):
    root = Path(folder)
    files = {}
    total = 0
    for slot in HEADERS:
        path = root / f"{slot}.csv"
        if not path.is_file():
            continue
        with path.open("rb") as file:
            content = file.read(MAX_FILE + 1)
        total += len(content)
        if len(content) > MAX_FILE or total > MAX_BUNDLE:
            raise InputError(f"CSV size limit exceeded while reading {path.name}.")
        files[slot] = content
    return files


def seed(store):
    original, _ = store.publish(read_folder(GOLDEN), DEMO_DATES)
    corrected, _ = store.publish(
        read_folder(GOLDEN / "correction"), DEMO_DATES, original,
        "Removed duplicate R-C-035 and regenerated R-C-044 using the effective 1.25000000 EUR rate.",
    )
    return {"original": original, "corrected": corrected}
