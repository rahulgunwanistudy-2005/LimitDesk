"""Exercise the built Next.js entry point and binary responses via ASGI."""
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from limitdesk.api import create_app


def main():
    root = Path(__file__).resolve().parent.parent
    with TemporaryDirectory(prefix="limitdesk-smoke-") as work:
        with TestClient(create_app(Path(work) / "db.sqlite", static_dir=root / "web" / "out")) as client:
            index = client.get("/")
            assert index.status_code == 200 and "LimitDesk" in index.text
            scripts = re.findall(r'src="(/_next/[^"]+\.js)"', index.text)
            assert scripts and all(client.get(script).status_code == 200 for script in scripts)
            session = client.get("/api/session").json()
            original, corrected = session["demo"]["original"], session["demo"]["corrected"]
            for run, status in ((original, "potential_breach"), (corrected, "confirmed_breach")):
                report = client.get(f"/api/runs/{run}").json()["report"]
                assert report["limits"][0]["status"] == status
                for kind, magic in (("pdf", b"%PDF-"), ("xlsx", b"PK"), ("csv", b"\xef\xbb\xbfRun ID")):
                    response = client.get(f"/api/runs/{run}/export/{kind}")
                    assert response.status_code == 200 and response.content.startswith(magic)
            print(f"Static ASGI smoke passed: {len(scripts)} scripts, 2 immutable runs, 6 downloads.")


if __name__ == "__main__":
    main()
