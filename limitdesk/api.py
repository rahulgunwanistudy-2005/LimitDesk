"""Local and read-only HTTP entry point."""
from __future__ import annotations

import json
import os
import secrets
from pathlib import Path

from fastapi import FastAPI, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from .contracts import HEADERS, MAX_BUNDLE, MAX_FILE, SLOTS, Dates, InputError
from .demo import seed
from .positions import ACTIONS, LABELS
from .store import Conflict, NotFound, Store

FILENAME_TO_SLOT = {f"{slot}.csv": slot for slot in HEADERS}
MAX_REQUEST = MAX_BUNDLE + 8 * 1024 * 1024
LOCAL_PEERS = {"127.0.0.1", "::1"}


class MutationDenied(ValueError):
    pass


class RequestTooLarge(ValueError):
    pass


def enforce_local(request: Request, mutable: bool):
    if not mutable:
        raise MutationDenied("The shared walkthrough is read-only. Start a local session to submit files or review.")
    host = request.headers.get("host", "")
    hostname = host.rsplit(":", 1)[0] if host.count(":") == 1 else host
    expected_origin = f"http://{host}"
    origin = request.headers.get("origin", "")
    if (
        not request.client or request.client.host not in LOCAL_PEERS
        or hostname not in {"127.0.0.1", "localhost"}
        or request.headers.get("x-limitdesk-action") != "local"
        or not secrets.compare_digest(origin, expected_origin)
    ):
        raise MutationDenied("Open the workstation on localhost to submit changes.")


async def request_json(request):
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise InputError("Submit an application/json request.")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > MAX_REQUEST:
            raise RequestTooLarge("Request exceeds the upload limit.")
    try:
        value = json.loads(body)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise InputError("The request must contain valid JSON.") from exc
    if not isinstance(value, dict):
        raise InputError("Submit a JSON object.")
    return value


def read_files(payload):
    if not isinstance(payload, dict) or set(payload) - FILENAME_TO_SLOT.keys():
        raise InputError("Use the documented CSV filenames.")
    files = {}
    size = 0
    for filename, content in payload.items():
        if not isinstance(content, str):
            raise InputError(f"{filename} must contain UTF-8 CSV text.")
        try:
            data = content.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise InputError(f"{filename} is not valid UTF-8 text.") from exc
        size += len(data)
        if len(data) > MAX_FILE or size > MAX_BUNDLE:
            raise RequestTooLarge("CSV inputs exceed the upload limit.")
        files[FILENAME_TO_SLOT[filename]] = data
    return files


def summarize(run):
    report = run["report"]
    returned = {key: value for key, value in report.items() if key != "reconciliation"}
    drivers = report["movement"]["drivers"]
    returned["movement"] = {**report["movement"], "drivers": drivers[:100], "driverCount": len(drivers)}
    return {**run, "report": returned}



def page_row(index, row):
    return {
        **row, "index": index, "lendingCount": len(row["lending"]), "riskCount": len(row["risk"]),
        "lending": row["lending"][:25], "risk": row["risk"][:25],
    }

def create_app(db_path, *, mutable=False, seeded=True, static_dir=None):
    store = Store(db_path)
    demo = seed(store) if seeded else None
    app = FastAPI(title="LimitDesk", version="1.0.0", docs_url=None, redoc_url=None, openapi_url=None)

    @app.exception_handler(InputError)
    @app.exception_handler(Conflict)
    @app.exception_handler(NotFound)
    @app.exception_handler(RequestTooLarge)
    @app.exception_handler(MutationDenied)
    async def control_error(_request, exc):
        status = {InputError: 422, Conflict: 409, NotFound: 404, RequestTooLarge: 413, MutationDenied: 403}
        return JSONResponse({"detail": str(exc)}, status_code=status[type(exc)])

    @app.middleware("http")
    async def headers(request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/session")
    def session():
        return {"mutable": mutable, "demo": demo, "flagLabels": LABELS, "flagActions": ACTIONS}

    @app.get("/api/runs")
    def runs():
        return {"runs": store.recent()}

    @app.get("/api/runs/{run_id}")
    def run(run_id: str):
        return summarize(store.get(run_id))

    @app.get("/api/runs/{run_id}/rows")
    def rows(
        run_id: str, period: str = Query("current", pattern="^(current|prior|all)$"),
        state: str = Query("all", pattern="^(all|exceptions|matched|break|unmatched|quarantined)$"),
        search: str = Query("", max_length=80), offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=100),
    ):
        report = store.get(run_id)["report"]
        stamp = None if period == "all" else report["asOf"] if period == "current" else report["priorDate"]
        term = search.casefold()
        selected = []
        for row_index, row in enumerate(report["reconciliation"]):
            if stamp and row["asOf"] != stamp:
                continue
            if state == "exceptions" and not row["flags"]:
                continue
            if state not in {"exceptions", "all"} and row["state"] != state:
                continue
            if term:
                values = [row["facility"] or "", row["group"] or ""]
                values += [p["original"]["record_id"] for p in row["lending"] + row["risk"]]
                if not any(term in value.casefold() for value in values):
                    continue
            selected.append((row_index, row))
        return {"total": len(selected), "rows": [page_row(i, row) for i, row in selected[offset:offset + limit]]}

    @app.get("/api/runs/{run_id}/rows/{row_index}")
    def row(run_id: str, row_index: int):
        values = store.get(run_id)["report"]["reconciliation"]
        if not 0 <= row_index < len(values):
            raise NotFound("Reconciliation row does not exist.")
        return {"row": page_row(row_index, values[row_index])}

    @app.get("/api/runs/{run_id}/inputs/{filename}")
    def input_file(run_id: str, filename: str):
        if filename not in FILENAME_TO_SLOT:
            raise NotFound("Input file does not exist.")
        content = store.files(run_id).get(FILENAME_TO_SLOT[filename])
        if content is None:
            raise NotFound("Input file does not exist.")
        return Response(content, media_type="application/octet-stream",
                        headers={"Content-Disposition": f'attachment; filename="{filename}"'})

    @app.get("/api/demo/{filename}")
    def sample(filename: str):
        if not demo or filename not in FILENAME_TO_SLOT:
            raise NotFound("Sample does not exist.")
        content = store.files(demo["corrected"]).get(FILENAME_TO_SLOT[filename])
        if content is None:
            raise NotFound("Sample does not exist.")
        return Response(content, media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{filename}"'})

    @app.get("/api/runs/{run_id}/export/{kind}")
    def download(run_id: str, kind: str):
        from .exports import export

        content, media, name = export(store.get(run_id), kind)
        return Response(content, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'})

    # Read the request stream asynchronously, with CPU and SQLite work off the event loop.
    @app.post("/api/runs")
    async def publish(request: Request):
        from starlette.concurrency import run_in_threadpool

        enforce_local(request, mutable)
        body = await request_json(request)
        prior, current = body.get("priorDate"), body.get("asOf")
        if not isinstance(prior, str) or not isinstance(current, str):
            raise InputError("Both business dates are required.")
        result, created = await run_in_threadpool(
            store.publish, read_files(body.get("files")), Dates.parse(prior, current),
        )
        return JSONResponse({"id": result, "created": created}, status_code=201 if created else 200)

    @app.post("/api/runs/{run_id}/corrections")
    async def corrections(run_id: str, request: Request):
        from starlette.concurrency import run_in_threadpool

        enforce_local(request, mutable)
        body = await request_json(request)
        result, created = await run_in_threadpool(
            store.publish, read_files(body.get("files")), None, run_id, body.get("note"),
        )
        return JSONResponse({"id": result, "created": created}, status_code=201 if created else 200)

    @app.post("/api/runs/{run_id}/review")
    async def review(run_id: str, request: Request):
        from starlette.concurrency import run_in_threadpool

        enforce_local(request, mutable)
        body = await request_json(request)
        if not isinstance(body.get("decision"), str):
            raise InputError("Select acknowledged or returned.")
        result = await run_in_threadpool(store.review, run_id, body.get("version"), body["decision"], body.get("note"))
        return summarize(result)

    if static_dir and (Path(static_dir) / "index.html").is_file():
        root = Path(static_dir)
        app.mount("/_next", StaticFiles(directory=root / "_next"), name="next")

        @app.get("/", include_in_schema=False)
        def workstation():
            return FileResponse(root / "index.html", headers={"Cache-Control": "no-cache"})

    return app


def build():
    root = Path(__file__).resolve().parent.parent
    return create_app(
        os.getenv("LIMITDESK_DB", str(root / ".local" / "limitdesk.sqlite")),
        mutable=os.getenv("LIMITDESK_MODE") == "local",
        seeded=os.getenv("LIMITDESK_SEED", "1") == "1",
        static_dir=root / "web" / "out",
    )
