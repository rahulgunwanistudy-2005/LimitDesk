"""Regenerate the reviewer samples from the golden CSVs."""
from pathlib import Path
from tempfile import TemporaryDirectory

from limitdesk.demo import seed
from limitdesk.exports import export
from limitdesk.store import Store


def main():
    folder = Path(__file__).resolve().parent.parent / "docs" / "samples"
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="limitdesk-samples-") as work:
        store = Store(Path(work) / "runs.sqlite")
        demo = seed(store)
        for state, kind, name in (
            ("original", "csv", "initial-exceptions.csv"),
            ("corrected", "pdf", "golden-control-pack.pdf"),
            ("corrected", "xlsx", "golden-control-workbook.xlsx"),
        ):
            data, _, _ = export(store.get(demo[state]), kind)
            (folder / name).write_bytes(data)
            print(f"{name}: {len(data)} bytes")


if __name__ == "__main__":
    main()
