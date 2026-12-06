"""Measure deterministic CSV parsing, calculation and optional durable publication."""
import argparse
import csv
import io
import json
import platform
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

from limitdesk.contracts import HEADERS, SLOTS
from limitdesk.demo import DEMO_DATES
from limitdesk.engine import calculate
from limitdesk.store import Store


def make_csv(slot, rows):
    target = io.StringIO(newline="")
    writer = csv.writer(target, lineterminator="\n")
    writer.writerow(HEADERS[slot])
    writer.writerows(rows)
    return target.getvalue().encode()


def dataset(position_rows):
    facilities = position_rows // 4
    files = {}
    for slot in SLOTS:
        as_of = DEMO_DATES.for_slot(slot)
        source = slot.split("_")[1]
        files[slot] = make_csv(slot, (
            (f"ROW-{i}", str(as_of), f"{as_of}T17:10:00Z", source.upper(), f"F-{i}", "USD",
             "1040.00" if slot.startswith("current") else "1000.00", "1.00",
             str(DEMO_DATES.prior), "1040.00" if slot.startswith("current") else "1000.00")
            for i in range(facilities)
        ))
    files["fx"] = make_csv("fx", [("USD", str(DEMO_DATES.prior), "1.00")])
    files["limits"] = make_csv("limits", [("COMMERCIAL", "PORTFOLIO", str(DEMO_DATES.prior), "USD", "999999999.00")])
    files["mapping"] = make_csv("mapping", (
        (source, source.upper(), f"F-{i}", "COMMERCIAL", f"F-{i}", f"GROUP-{i % 100}")
        for source in ("lending", "risk") for i in range(facilities)
    ))
    return files, facilities


def bench(position_rows, repeat):
    files, facilities = dataset(position_rows)
    samples, publishes = [], []
    for _ in range(repeat):
        start = time.perf_counter()
        result = calculate(files, DEMO_DATES)
        samples.append(time.perf_counter() - start)
        assert result["validation"] == "validated"
        assert result["movement"]["changeUsd"] == f"{40 * facilities}.00"
        del result
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder) / "runs.sqlite")
            start = time.perf_counter()
            run, fresh = store.publish(files, DEMO_DATES)
            publishes.append(time.perf_counter() - start)
            assert run and fresh and len(store.recent()) == 1
    return {
        "position_rows": position_rows,
        "reference_rows": facilities * 2 + 2,
        "input_bytes": sum(map(len, files.values())),
        "engine_seconds": [round(n, 3) for n in samples],
        "engine_median_seconds": round(statistics.median(samples), 3),
        "publish_seconds": [round(n, 3) for n in publishes],
        "publish_median_seconds": round(statistics.median(publishes), 3),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--positions", nargs="+", type=int, default=[10000, 100000])
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args()
    if args.repeat < 1 or any(v < 4 or v % 4 or v > 100000 for v in args.positions):
        parser.error("Positions must be a multiple of four up to 100,000. Repeat must be positive.")
    host = {"os": platform.platform(), "python": platform.python_version(), "architecture": platform.machine()}
    if platform.system() == "Darwin":
        monitor = subprocess.run(["system_profiler", "SPHardwareDataType"], capture_output=True, text=True, check=False)
        host.update({line.split(": ", 1)[0].strip(): line.split(": ", 1)[1]
                     for line in monitor.stdout.splitlines() if line.strip().startswith(("Chip: ", "Memory: "))})
    print(json.dumps({"environment": host, "results": [bench(size, args.repeat) for size in args.positions]}, indent=2))


if __name__ == "__main__":
    main()
