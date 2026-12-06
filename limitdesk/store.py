"""Transactional, single-node storage for immutable inputs and run revisions."""
import json
import sqlite3
import zlib
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .contracts import RULES, VERSION, Dates, InputError, digest, stable
from .engine import calculate


class NotFound(LookupError):
    pass


class Conflict(ValueError):
    pass


SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    parent_id TEXT REFERENCES runs(id),
    created_at TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    decision TEXT,
    validation TEXT NOT NULL,
    limit_status TEXT NOT NULL,
    as_of TEXT NOT NULL,
    exception_count INTEGER NOT NULL,
    report BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS payloads (
    sha256 TEXT PRIMARY KEY,
    bytes BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS inputs (
    run_id TEXT NOT NULL REFERENCES runs(id),
    slot TEXT NOT NULL,
    sha256 TEXT NOT NULL REFERENCES payloads(sha256),
    PRIMARY KEY (run_id, slot)
);
CREATE TABLE IF NOT EXISTS events (
    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES runs(id),
    created_at TEXT NOT NULL,
    role TEXT NOT NULL,
    kind TEXT NOT NULL,
    note TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS runs_parent ON runs(parent_id);
CREATE INDEX IF NOT EXISTS events_run ON events(run_id, sequence);
"""


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def checked_note(note, required=True):
    if not isinstance(note, str) or len(note) > 500 or any(ord(char) < 32 for char in note):
        raise InputError("Use a single-line note of up to 500 characters.")
    note = note.strip()
    if required and not note:
        raise InputError("Enter a reason for this action.")
    return note


class Store:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.executescript(SCHEMA)

    @contextmanager
    def connection(self, write=False):
        db = sqlite3.connect(self.path, timeout=15, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
            if write:
                db.commit()
        except BaseException:
            if write:
                db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def event(db, run_id, role, kind, note):
        db.execute(
            "INSERT INTO events (run_id, created_at, role, kind, note) VALUES (?, ?, ?, ?, ?)",
            (run_id, now(), role, kind, note),
        )

    def publish(self, files, dates: Dates, parent_id=None, note=""):
        note = checked_note(note, required=bool(parent_id))
        if parent_id:
            old = self.get(parent_id)
            dates = Dates.parse(old["report"]["priorDate"], old["report"]["asOf"])
            previous = self.files(parent_id)
            if not files or all(previous.get(slot) == data for slot, data in files.items()):
                raise InputError("Submit at least one changed CSV to create a correction.")
            files = {**previous, **files}
        hashes = {slot: digest(data) for slot, data in files.items()}
        run_id = digest(stable({
            "contract": VERSION, "rules": RULES, "prior": str(dates.prior), "current": str(dates.current),
            "parent": parent_id, "files": hashes,
        }))[:24]
        with self.connection() as db:
            if db.execute("SELECT 1 FROM runs WHERE id = ?", (run_id,)).fetchone():
                return run_id, False
        report = calculate(files, dates)
        compressed_report = zlib.compress(stable(report), level=4)
        compressed_files = {slot: zlib.compress(data, level=4) for slot, data in files.items()}
        with self.connection(write=True) as db:
            if db.execute("SELECT 1 FROM runs WHERE id = ?", (run_id,)).fetchone():
                return run_id, False
            if parent_id and db.execute("SELECT 1 FROM runs WHERE parent_id = ?", (parent_id,)).fetchone():
                raise Conflict("This input version already has a correction. Open the latest version and retry.")
            db.execute(
                """INSERT INTO runs (id, parent_id, created_at, validation, limit_status, as_of, exception_count, report)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (run_id, parent_id, now(), report["validation"], report["limits"][0]["status"],
                 report["asOf"], report["exceptionCount"], compressed_report),
            )
            for slot, checksum in hashes.items():
                db.execute("INSERT OR IGNORE INTO payloads VALUES (?, ?)", (checksum, compressed_files[slot]))
                db.execute("INSERT INTO inputs VALUES (?, ?, ?)", (run_id, slot, checksum))
            self.event(db, run_id, "Demo analyst", "corrected" if parent_id else "published",
                       note or "Published the submitted inputs.")
        return run_id, True

    def get(self, run_id):
        with self.connection() as db:
            # Metadata, report, successor, and events must come from the same read snapshot.
            db.execute("BEGIN")
            row = db.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
            if row is None:
                raise NotFound("Run does not exist.")
            events = db.execute(
                "SELECT sequence, created_at, role, kind, note FROM events WHERE run_id = ? ORDER BY sequence", (run_id,)
            )
            child = db.execute("SELECT id FROM runs WHERE parent_id = ?", (run_id,)).fetchone()
            return {
                "id": row["id"], "parentId": row["parent_id"], "childId": child["id"] if child else None,
                "createdAt": row["created_at"], "version": row["version"], "decision": row["decision"],
                "events": [dict(event) for event in events], "report": json.loads(zlib.decompress(row["report"])),
            }

    def files(self, run_id):
        with self.connection() as db:
            return {
                row["slot"]: zlib.decompress(row["bytes"])
                for row in db.execute(
                    "SELECT slot, bytes FROM inputs JOIN payloads USING (sha256) WHERE run_id = ?", (run_id,)
                )
            }

    def recent(self):
        with self.connection() as db:
            return [
                dict(row) for row in db.execute(
                    """SELECT id, parent_id, created_at, version, decision, validation, limit_status, as_of, exception_count
                       FROM runs ORDER BY rowid DESC LIMIT 100"""
                )
            ]

    def review(self, run_id, expected_version, decision, note):
        note = checked_note(note)
        if decision not in ("acknowledged", "returned"):
            raise InputError("Select acknowledged or returned.")
        if type(expected_version) is not int or expected_version < 1:
            raise InputError("Provide the current positive review version.")
        with self.connection(write=True) as db:
            row = db.execute("SELECT version, validation FROM runs WHERE id = ?", (run_id,)).fetchone()
            if row is None:
                raise NotFound("Run does not exist.")
            if row["version"] != expected_version:
                raise Conflict("Another review changed this run. Reload the current version and retry.")
            if db.execute("SELECT 1 FROM runs WHERE parent_id = ?", (run_id,)).fetchone():
                raise Conflict("This run has been superseded. Review the latest version.")
            if decision == "acknowledged" and row["validation"] != "validated":
                raise Conflict("Resolve data exceptions before acknowledging the control result.")
            db.execute("UPDATE runs SET decision = ?, version = version + 1 WHERE id = ?", (decision, run_id))
            self.event(db, run_id, "Demo reviewer", decision, note)
        return self.get(run_id)
