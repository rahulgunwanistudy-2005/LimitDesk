"""Serve isolated mutable or read-only browser fixtures."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn

from limitdesk.api import create_app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--read-only", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    with TemporaryDirectory(prefix="limitdesk-browser-") as folder:
        app = create_app(
            Path(folder) / "runs.sqlite", mutable=not args.read_only, seeded=args.read_only,
            static_dir=root / "web" / "out",
        )
        uvicorn.run(app, host="127.0.0.1", port=args.port, proxy_headers=False)


if __name__ == "__main__":
    main()
