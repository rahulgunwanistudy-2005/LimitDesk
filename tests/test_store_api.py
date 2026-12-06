from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from limitdesk.api import create_app
from limitdesk.contracts import InputError
from limitdesk.demo import DEMO_DATES
from limitdesk.store import Conflict, Store

LOCAL = {"origin": "http://localhost", "x-limitdesk-action": "local"}


def test_repeated_input_atomic_correction_failed_rerun_preservation(tmp_path, raw_files, clean_files):
    store = Store(tmp_path / "db.sqlite")
    with ThreadPoolExecutor(2) as pool:
        replies = list(pool.map(lambda _: store.publish(raw_files, DEMO_DATES), range(2)))
    assert {created for _, created in replies} == {True, False}
    original_id = replies[0][0]
    before = store.get(original_id)
    with pytest.raises(InputError):
        store.publish({"current_risk": b"wrong"}, None, original_id, "Wrong file")
    assert store.get(original_id) == before
    assert len(store.recent()) == 1
    corrected_id, created = store.publish({"current_risk": clean_files["current_risk"]}, None, original_id, "Regenerated")
    assert created and corrected_id != original_id
    assert store.publish({"current_risk": clean_files["current_risk"]}, None, original_id, "Repeated") == (corrected_id, False)
    assert store.get(original_id)["childId"] == corrected_id
    assert store.files(original_id) == raw_files and store.files(corrected_id) == clean_files
    assert store.get(corrected_id)["events"][0]["kind"] == "corrected"


def test_concurrent_review_uses_optimistic_version(tmp_path, clean_files):
    store = Store(tmp_path / "db.sqlite")
    run_id, _ = store.publish(clean_files, DEMO_DATES)
    def review(decision):
        try:
            return store.review(run_id, 1, decision, "Reviewed with demo role")["decision"]
        except Conflict:
            return "conflict"
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(review, ("acknowledged", "returned")))
    assert results.count("conflict") == 1
    run = store.get(run_id)
    assert run["version"] == 2 and len(run["events"]) == 2
    assert run["report"]["resultDigest"] == store.get(run_id)["report"]["resultDigest"]


def payload(files):
    return {"priorDate": str(DEMO_DATES.prior), "asOf": str(DEMO_DATES.current),
            "files": {f"{key}.csv": value.decode() for key, value in files.items()}}


def test_api_upload_correction_and_controls(tmp_path, raw_files, clean_files):
    app = create_app(tmp_path / "db.sqlite", mutable=True, seeded=False)
    client = TestClient(app, base_url="http://localhost", client=("127.0.0.1", 5000))
    assert client.post("/api/runs", json=payload(raw_files)).status_code == 403
    assert client.post("/api/runs", json={**payload(raw_files), "files": {"../fx.csv": "x"}}, headers=LOCAL).status_code == 422
    response = client.post("/api/runs", json=payload(raw_files), headers=LOCAL)
    assert response.status_code == 201
    run = response.json()["id"]
    assert client.post("/api/runs", json=payload(raw_files), headers=LOCAL).status_code == 200
    assert client.get(f"/api/runs/{run}/rows?state=exceptions&search=R-C-044").json()["total"] == 1
    assert client.get(f"/api/runs/{run}/inputs/current_risk.csv").content == raw_files["current_risk"]
    dirty_review = {"version": 1, "decision": "acknowledged", "note": "Demo check"}
    assert client.post(f"/api/runs/{run}/review", json=dirty_review, headers=LOCAL).status_code == 409
    correction = {"files": {"current_risk.csv": clean_files["current_risk"].decode()}, "note": "Reconciled FX and duplicate"}
    result = client.post(f"/api/runs/{run}/corrections", json=correction, headers=LOCAL)
    assert result.status_code == 201
    fixed = result.json()["id"]
    assert client.get(f"/api/runs/{fixed}").json()["report"]["limits"][0]["status"] == "confirmed_breach"
    assert client.post(f"/api/runs/{fixed}/review", json=dirty_review, headers=LOCAL).status_code == 200
    assert client.post(f"/api/runs/{fixed}/review", json=dirty_review, headers=LOCAL).status_code == 409
    assert client.get("/api/runs/missing").status_code == 404


def test_shared_walkthrough_rejects_mutations(tmp_path, raw_files):
    client = TestClient(create_app(tmp_path / "db.sqlite"), base_url="http://localhost", client=("127.0.0.1", 5000))
    session = client.get("/api/session").json()
    assert not session["mutable"] and session["demo"]["corrected"]
    assert len(client.get("/api/runs").json()["runs"]) == 2
    assert client.post("/api/runs", json=payload(raw_files), headers=LOCAL).status_code == 403
