"""SQLite session store using only the standard library.

The database lives at `SECONDHANDS_DB_PATH` when that environment variable is set,
otherwise at `data/secondhands.sqlite` relative to the working directory; `data/` is
git-ignored. Participants are stored by role label only (for example `P-A`), never by
name. Frames and keypoint sequences are never stored here: a session row holds the
`session_summary`, the thresholds in force, the runtime description, an optional
clinician note, an optional reference time (a stopwatch time entered after the test, for
validation), and the file name of an optional keypoint trace; `rep_events` holds the
per-repetition events; `baselines` points at the session a participant's later sessions
are compared with. Keypoint traces, when a session asks for one, are separate JSONL files
of joints only (never video) in a `traces/` folder beside the database.

Each public method opens its own connection, so the store can be called from any
thread.
"""

import json
import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path("data/secondhands.sqlite")
DB_PATH_ENV = "SECONDHANDS_DB_PATH"

SCHEMA = """
CREATE TABLE IF NOT EXISTS participants (
    id INTEGER PRIMARY KEY,
    role_label TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    participant_id INTEGER NOT NULL REFERENCES participants(id),
    protocol TEXT NOT NULL,
    exercise TEXT NOT NULL,
    started_at TEXT NOT NULL,
    ended_at TEXT NOT NULL,
    reps INTEGER NOT NULL,
    duration_ms INTEGER,
    quality TEXT,
    runtime TEXT,
    model TEXT,
    median_inference_ms REAL,
    thresholds TEXT NOT NULL,
    summary TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    reference_ms INTEGER,
    trace_file TEXT,
    review_status TEXT,
    review_note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS rep_events (
    id INTEGER PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    rep INTEGER NOT NULL,
    event_type TEXT NOT NULL,
    t_ms INTEGER,
    event TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS rep_events_session ON rep_events(session_id, id);
CREATE TABLE IF NOT EXISTS baselines (
    id INTEGER PRIMARY KEY,
    participant_id INTEGER NOT NULL REFERENCES participants(id),
    protocol TEXT NOT NULL,
    session_id TEXT NOT NULL REFERENCES sessions(id),
    recorded TEXT NOT NULL,
    UNIQUE (participant_id, protocol)
);
"""


def resolve_db_path(path: str | Path | None = None) -> Path:
    """The explicit path, else `SECONDHANDS_DB_PATH`, else `data/secondhands.sqlite`."""
    if path is not None:
        return Path(path)
    return Path(os.environ.get(DB_PATH_ENV) or DEFAULT_DB_PATH)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _row(cursor_row: sqlite3.Row) -> dict[str, Any]:
    return dict(cursor_row)


class SessionStore:
    """Persist tracker sessions. `path=":memory:"` is not supported; use a temp file."""

    def __init__(self, path: str | Path | None = None):
        self.path = resolve_db_path(path)
        self._ready = False

    def _connect(self) -> sqlite3.Connection:
        """Open a connection; the file and schema are created on first use, not on import."""
        if not self._ready:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        if not self._ready:
            connection.executescript(SCHEMA)
            # Databases made before these columns existed gain them in place.
            columns = {row["name"] for row in connection.execute("PRAGMA table_info(sessions)")}
            for name, kind in (
                ("reference_ms", "INTEGER"),
                ("trace_file", "TEXT"),
                ("review_status", "TEXT"),
                ("review_note", "TEXT NOT NULL DEFAULT ''"),
            ):
                if name not in columns:
                    connection.execute(f"ALTER TABLE sessions ADD COLUMN {name} {kind}")
            connection.commit()
            self._ready = True
        return connection

    @property
    def traces_dir(self) -> Path:
        """Where keypoint traces are written: `traces/` beside the database."""
        return self.path.parent / "traces"

    # Participants ---------------------------------------------------------------

    def ensure_participant(self, role_label: str) -> int:
        """Return the id for a role label, creating the row on first use."""
        label = validate_role_label(role_label)
        with self._connect() as connection:
            connection.execute(
                "INSERT OR IGNORE INTO participants (role_label, created_at) VALUES (?, ?)",
                (label, _now()),
            )
            row = connection.execute(
                "SELECT id FROM participants WHERE role_label = ?", (label,)
            ).fetchone()
        return int(row["id"])

    def participants(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id, role_label, created_at FROM participants ORDER BY role_label"
            ).fetchall()
        return [_row(row) for row in rows]

    # Sessions -------------------------------------------------------------------

    def save_session(
        self,
        summary: dict[str, Any],
        *,
        participant_label: str,
        thresholds: dict[str, Any],
        events: list[dict[str, Any]],
        started_at: str,
        ended_at: str | None = None,
        runtime: str | None = None,
        model: str | None = None,
        note: str = "",
        trace_file: str | None = None,
    ) -> str:
        """Store one finished session with its per-rep events. Returns the session id."""
        session_id = str(summary["session_id"])
        participant_id = self.ensure_participant(participant_label)
        kept = [
            event
            for event in events
            if event.get("type")
            in (
                "rep_event",
                "stand",
                "shallow_attempt",
                "step",
                "hold_start",
                "hold_end",
                "foot_down",
            )
        ]
        with self._connect() as connection:
            connection.execute(
                """
                INSERT OR REPLACE INTO sessions (
                    id, participant_id, protocol, exercise, started_at, ended_at, reps,
                    duration_ms, quality, runtime, model, median_inference_ms, thresholds,
                    summary, note, trace_file
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    participant_id,
                    str(summary.get("protocol", "")),
                    str(summary.get("exercise", "")),
                    started_at,
                    ended_at or _now(),
                    int(summary.get("reps") or 0),
                    summary.get("duration_ms"),
                    summary.get("quality"),
                    runtime,
                    model,
                    summary.get("median_inference_ms"),
                    json.dumps(thresholds, sort_keys=True),
                    json.dumps(summary, allow_nan=False),
                    note,
                    trace_file,
                ),
            )
            connection.execute("DELETE FROM rep_events WHERE session_id = ?", (session_id,))
            connection.executemany(
                "INSERT INTO rep_events (session_id, rep, event_type, t_ms, event) "
                "VALUES (?, ?, ?, ?, ?)",
                [
                    (
                        session_id,
                        int(event.get("rep") or 0),
                        str(event["type"]),
                        event.get("t_ms", event.get("seated_ms")),
                        json.dumps(event, allow_nan=False),
                    )
                    for event in kept
                ],
            )
        return session_id

    def set_reference(self, session_id: str, seconds: float | None) -> int | None:
        """Store a reference time (stopwatch, seconds) for a session; `None` clears it.

        Returns the stored milliseconds. Raises `KeyError` for an unknown session.
        """
        if seconds is None:
            reference_ms = None
        else:
            if isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
                raise ValueError("Reference time must be a number of seconds")
            if not 0 < seconds <= 3600:
                raise ValueError("Reference time must be between 0 and 3600 seconds")
            reference_ms = round(seconds * 1000)
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE sessions SET reference_ms = ? WHERE id = ?", (reference_ms, session_id)
            )
        if cursor.rowcount == 0:
            raise KeyError(session_id)
        return reference_ms

    def delete_sessions(self, session_ids: list[str]) -> list[dict[str, Any]]:
        """Delete sessions (their events and any baseline pointing at them).

        Returns the deleted rows' id and trace file so the caller can move the trace
        aside; unknown ids are skipped.
        """
        ids = [str(i) for i in session_ids if isinstance(i, str) and i]
        if not ids:
            return []
        marks = ",".join("?" * len(ids))
        with self._connect() as connection:
            rows = connection.execute(
                f"SELECT id, trace_file FROM sessions WHERE id IN ({marks})", ids
            ).fetchall()
            found = [row["id"] for row in rows]
            if found:
                marks = ",".join("?" * len(found))
                connection.execute(f"DELETE FROM rep_events WHERE session_id IN ({marks})", found)
                connection.execute(f"DELETE FROM baselines WHERE session_id IN ({marks})", found)
                connection.execute(f"DELETE FROM sessions WHERE id IN ({marks})", found)
        return [_row(row) for row in rows]

    def set_review(self, session_id: str, status: str | None, note: str = "") -> bool:
        """A reviewer's decision on a session: accepted, rejected or needs_review (None clears)."""
        if status not in (None, "accepted", "rejected", "needs_review"):
            raise ValueError("Review status must be accepted, rejected or needs_review")
        if not isinstance(note, str) or len(note) > 2000:
            raise ValueError("Review note must be a string of at most 2000 characters")
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE sessions SET review_status = ?, review_note = ? WHERE id = ?",
                (status, note, session_id),
            )
        return cursor.rowcount > 0

    def set_note(self, session_id: str, note: str) -> bool:
        if not isinstance(note, str) or len(note) > 4000:
            raise ValueError("Note must be a string of at most 4000 characters")
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE sessions SET note = ? WHERE id = ?", (note, session_id)
            )
        return cursor.rowcount > 0

    def list_sessions(self, limit: int = 200) -> list[dict[str, Any]]:
        """Newest first, one row per session, without the per-rep events."""
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT s.id, p.role_label AS participant_label, s.protocol, s.exercise,
                       s.started_at, s.ended_at, s.reps, s.duration_ms, s.quality, s.runtime,
                       s.model, s.median_inference_ms, s.note, s.reference_ms, s.trace_file,
                       s.review_status, s.review_note,
                       json_extract(s.summary, '$.classifier_agreement') AS classifier_agreement,
                       EXISTS (SELECT 1 FROM baselines b WHERE b.session_id = s.id) AS is_baseline
                FROM sessions s JOIN participants p ON p.id = s.participant_id
                ORDER BY s.started_at DESC, s.rowid DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [{**_row(row), "is_baseline": bool(row["is_baseline"])} for row in rows]

    def all_records(self, limit: int = 20000) -> list[dict[str, Any]]:
        """Every stored session with its parsed summary, newest first, for analysis."""
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT s.id, p.role_label AS participant_label, s.protocol, s.exercise,
                       s.started_at, s.ended_at, s.reps, s.duration_ms, s.quality, s.runtime,
                       s.model, s.median_inference_ms, s.note, s.reference_ms, s.trace_file,
                       s.review_status, s.review_note, s.summary
                FROM sessions s JOIN participants p ON p.id = s.participant_id
                ORDER BY s.started_at DESC, s.rowid DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        records = []
        for row in rows:
            record = _row(row)
            record["summary"] = json.loads(record["summary"])
            records.append(record)
        return records

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT s.*, p.role_label AS participant_label,
                       EXISTS (SELECT 1 FROM baselines b WHERE b.session_id = s.id) AS is_baseline
                FROM sessions s JOIN participants p ON p.id = s.participant_id WHERE s.id = ?
                """,
                (session_id,),
            ).fetchone()
            if row is None:
                return None
            events = connection.execute(
                "SELECT event FROM rep_events WHERE session_id = ? ORDER BY id", (session_id,)
            ).fetchall()
        record = _row(row)
        record.pop("participant_id", None)
        record["is_baseline"] = bool(record["is_baseline"])
        record["thresholds"] = json.loads(record["thresholds"])
        record["summary"] = json.loads(record["summary"])
        record["events"] = [json.loads(event["event"]) for event in events]
        return record

    # Baselines ------------------------------------------------------------------

    def mark_baseline(self, session_id: str) -> dict[str, Any]:
        """Make a stored session the baseline for its participant and protocol."""
        record = self.get_session(session_id)
        if record is None:
            raise KeyError(session_id)
        participant_id = self.ensure_participant(record["participant_label"])
        recorded = record["started_at"][:10]
        with self._connect() as connection:
            connection.execute(
                "INSERT OR REPLACE INTO baselines (participant_id, protocol, session_id, recorded) "
                "VALUES (?, ?, ?, ?)",
                (participant_id, record["protocol"], session_id, recorded),
            )
        return self.baseline_for(record["participant_label"], record["protocol"]) or {}

    def baseline_for(self, participant_label: str, protocol: str) -> dict[str, Any] | None:
        """The `baseline` object of the `session_summary` contract, or `None`."""
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT b.session_id, b.recorded, s.summary
                FROM baselines b
                JOIN participants p ON p.id = b.participant_id
                JOIN sessions s ON s.id = b.session_id
                WHERE p.role_label = ? AND b.protocol = ?
                """,
                (participant_label, protocol),
            ).fetchone()
        if row is None:
            return None
        summary = json.loads(row["summary"])
        baseline = {
            "session_id": row["session_id"],
            "recorded": row["recorded"],
            "reps": summary.get("reps"),
            "form_score": summary.get("form_score"),
            "median_rep_ms": summary.get("median_rep_ms"),
            "duration_ms": summary.get("duration_ms"),
        }
        score = summary.get("score") or {}
        if "total_s" in score:
            baseline["total_s"] = score["total_s"]
        return baseline

    # Export ---------------------------------------------------------------------

    def export_session(self, session_id: str) -> dict[str, Any] | None:
        """A self-contained assessment record. No frames, no names."""
        record = self.get_session(session_id)
        if record is None:
            return None
        summary = record["summary"]
        reps = [event for event in record["events"] if event["type"] == "rep_event"]
        stands = [event for event in record["events"] if event["type"] == "stand"]
        by_rep = {rep["rep"]: rep for rep in reps}
        transitions = [
            {
                "rep": stand["rep"],
                "sit_to_stand_ms": stand.get("rise_ms"),
                "stand_to_sit_ms": by_rep.get(stand["rep"], {}).get("sit_ms"),
                "duration_ms": by_rep.get(stand["rep"], {}).get("duration_ms"),
                "flags": sorted(
                    set(stand.get("flags", [])) | set(by_rep.get(stand["rep"], {}).get("flags", []))
                ),
                "quality": by_rep.get(stand["rep"], {}).get("quality", {}).get("status"),
            }
            for stand in stands
        ]
        if not transitions:
            transitions = [
                {
                    "rep": rep["rep"],
                    "sit_to_stand_ms": rep.get("rise_ms"),
                    "stand_to_sit_ms": rep.get("sit_ms"),
                    "duration_ms": rep.get("duration_ms"),
                    "flags": rep.get("flags", []),
                    "quality": rep.get("quality", {}).get("status"),
                }
                for rep in reps
            ]
        score = summary.get("score") or {}
        total_ms = (
            round(score["total_s"] * 1000)
            if score.get("total_s") is not None
            else summary.get("duration_ms")
        )
        return {
            "record_type": "secondhands.assessment",
            "version": 1,
            "session_id": record["id"],
            "participant_label": record["participant_label"],
            "protocol": record["protocol"],
            "exercise": record["exercise"],
            "started_at": record["started_at"],
            "ended_at": record["ended_at"],
            "total_time_ms": total_ms,
            "session_duration_ms": summary.get("duration_ms"),
            "reps": record["reps"],
            "cycles": summary.get("cycles"),
            "transitions": transitions,
            "quality": record["quality"],
            "flags": summary.get("flags", []),
            "score": score,
            "thresholds": record["thresholds"],
            "model": record["model"],
            "runtime": record["runtime"],
            "median_inference_ms": record["median_inference_ms"],
            "classifier_agreement": summary.get("classifier_agreement"),
            "classifier_median_ms": summary.get("classifier_median_ms"),
            "classifier_model": summary.get("classifier_model"),
            "classifier_runtime": summary.get("classifier_runtime"),
            "baseline": summary.get("baseline"),
            "baseline_delta": summary.get("baseline_delta"),
            "is_baseline": record["is_baseline"],
            "note": record["note"],
            "reference_time_ms": record.get("reference_ms"),
            "difference_from_reference_ms": (
                total_ms - record["reference_ms"]
                if total_ms is not None and record.get("reference_ms") is not None
                else None
            ),
            "trace_file": record.get("trace_file"),
            "review_status": record.get("review_status"),
            "review_note": record.get("review_note") or "",
            "frames": summary.get("frames"),
            "frames_with_person": summary.get("frames_with_person"),
            "source": summary.get("source", "rules"),
            "contains_video": False,
        }


def validate_role_label(label: Any) -> str:
    """Role labels are short identifiers such as `P-A`; never a name."""
    if not isinstance(label, str):
        raise ValueError("Participant label must be a string")
    label = label.strip()
    if not 1 <= len(label) <= 32:
        raise ValueError("Participant label must be 1 to 32 characters")
    if not all(ch.isalnum() or ch in "-_ " for ch in label):
        raise ValueError("Participant label may use letters, digits, space, hyphen, underscore")
    return label
