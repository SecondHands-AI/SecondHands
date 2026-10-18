"""SQLite records for assessments, through the standard library only.

One row per attempt holds the full assessment document as JSON next to the columns used for
listing. Baselines are one row per participant and protocol. Media lives next to the database
under ``media/<session_id>/`` and is managed by :mod:`secondhands.storage.media`.
"""

import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    participant TEXT NOT NULL,
    protocol_id TEXT NOT NULL,
    protocol_version TEXT NOT NULL,
    document TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS rep_events (
    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    id TEXT NOT NULL,
    rep INTEGER NOT NULL,
    phase TEXT NOT NULL,
    t_ms INTEGER NOT NULL,
    document TEXT NOT NULL,
    PRIMARY KEY (session_id, id)
);
CREATE TABLE IF NOT EXISTS baselines (
    participant TEXT NOT NULL,
    protocol_id TEXT NOT NULL,
    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    marked_at TEXT NOT NULL,
    PRIMARY KEY (participant, protocol_id)
);
"""

SUMMARY_KEYS = (
    "session_id",
    "created_at",
    "participant",
    "protocol_id",
    "protocol_version",
    "source",
    "exercise",
    "reps",
    "cycles",
    "outcome",
    "completion_ms",
    "elapsed_ms",
    "median_rep_ms",
    "form_score",
    "reasons",
    "quality",
    "runtime",
    "model",
    "recorded",
    "review_status",
    "baseline",
)


def now_iso():
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class Store:
    """The database file is created on first use, not at construction."""

    def __init__(self, path):
        self.path = Path(path)
        self._ready = False
        self.active_sessions = set()

    def _connect(self):
        if not self._ready:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(self.path, timeout=10)) as db:
                db.executescript(SCHEMA)
            self._ready = True
        db = sqlite3.connect(self.path, timeout=10)
        db.execute("PRAGMA foreign_keys = ON")
        return db

    # ----- writes ------------------------------------------------------------------------

    def save(self, document):
        """Insert or replace one assessment document (without the baseline flag)."""
        document = {k: v for k, v in document.items() if k not in ("baseline", "baseline_summary")}
        with closing(self._connect()) as db, db:
            db.execute(
                "INSERT INTO sessions VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET created_at=excluded.created_at, "
                "participant=excluded.participant, protocol_id=excluded.protocol_id, "
                "protocol_version=excluded.protocol_version, document=excluded.document",
                (
                    document["session_id"],
                    document["created_at"],
                    document["participant"],
                    document["protocol_id"],
                    document["protocol_version"],
                    json.dumps(document, allow_nan=False),
                ),
            )
            db.execute("DELETE FROM rep_events WHERE session_id = ?", (document["session_id"],))
            db.executemany(
                "INSERT INTO rep_events VALUES (?, ?, ?, ?, ?, ?)",
                [
                    (
                        document["session_id"],
                        event["id"],
                        event["rep"],
                        event["phase"],
                        event["t_ms"],
                        json.dumps(event, allow_nan=False),
                    )
                    for event in document.get("events", [])
                ],
            )

    def delete(self, session_id):
        with closing(self._connect()) as db, db:
            cursor = db.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
            return cursor.rowcount > 0

    def mark_baseline(self, session_id):
        document = self._load(session_id)
        if document is None:
            return False
        if document["outcome"] != "COMPLETE" or not document["quality"]["valid"]:
            raise ValueError("Only a complete assessment with valid quality can be a baseline")
        with closing(self._connect()) as db, db:
            db.execute(
                "INSERT OR REPLACE INTO baselines VALUES (?, ?, ?, ?)",
                (document["participant"], document["protocol_id"], session_id, now_iso()),
            )
        return True

    # ----- reads --------------------------------------------------------------------------

    def _load(self, session_id):
        with closing(self._connect()) as db:
            row = db.execute("SELECT document FROM sessions WHERE id = ?", (session_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def _baseline_for(self, participant, protocol_id):
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT session_id FROM baselines WHERE participant = ? AND protocol_id = ?",
                (participant, protocol_id),
            ).fetchone()
        return row[0] if row else None

    def get(self, session_id):
        """Return the assessment with baseline flags resolved, or None."""
        document = self._load(session_id)
        if document is None:
            return None
        baseline_id = self._baseline_for(document["participant"], document["protocol_id"])
        document["baseline"] = baseline_id == session_id
        document["baseline_summary"] = None
        if baseline_id and baseline_id != session_id:
            baseline = self._load(baseline_id)
            if (
                baseline is not None
                and baseline["source"] == document["source"]
                and baseline["protocol_version"] == document["protocol_version"]
                and baseline["protocol"] == document["protocol"]
            ):
                baseline["baseline"] = True
                document["baseline_summary"] = summary_of(baseline)
        return document

    def list(self):
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT document FROM sessions ORDER BY created_at DESC, id DESC"
            ).fetchall()
            baselines = {
                (participant, protocol_id): session_id
                for participant, protocol_id, session_id in db.execute(
                    "SELECT participant, protocol_id, session_id FROM baselines"
                )
            }
        summaries = []
        for (raw,) in rows:
            document = json.loads(raw)
            key = (document["participant"], document["protocol_id"])
            document["baseline"] = baselines.get(key) == document["session_id"]
            summaries.append(summary_of(document))
        return summaries


def summary_of(document):
    return {key: document.get(key) for key in SUMMARY_KEYS}
