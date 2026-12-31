"""Local SQLite storage. Summaries are queryable without decoding the full itinerary."""

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

from pydantic import BaseModel, TypeAdapter

from tripwise.catalog import CATALOG, MIDTOWN, LocalProvider
from tripwise.trip import Trip

DEFAULT_DATABASE = Path(__file__).resolve().parents[1] / "tripwise.sqlite3"
TRIP_JSON = TypeAdapter(Trip)


class SavedTrip(BaseModel):
    id: str
    name: str
    start_date: date
    end_date: date
    total_cents: int
    completed: int
    stops: int
    selected_day: int
    updated_at: datetime
    revision: int


class StaleRevision(Exception):
    """Another window has already saved a newer version."""


class TripStore:
    def __init__(self, path: Path, seed: Path = CATALOG):
        self.path = path
        # Keep old catalogs available to the trips that used them.
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS catalogs (
                    id INTEGER PRIMARY KEY,
                    payload TEXT NOT NULL UNIQUE
                );
                CREATE TABLE IF NOT EXISTS working_plans (
                    id TEXT PRIMARY KEY,
                    catalog_id INTEGER NOT NULL REFERENCES catalogs(id),
                    snapshot TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS saved_trips (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    start_date TEXT NOT NULL,
                    end_date TEXT NOT NULL,
                    total_cents INTEGER NOT NULL,
                    completed INTEGER NOT NULL,
                    stops INTEGER NOT NULL,
                    selected_day INTEGER NOT NULL,
                    updated_at TEXT NOT NULL,
                    revision INTEGER NOT NULL,
                    catalog_id INTEGER NOT NULL REFERENCES catalogs(id),
                    snapshot TEXT NOT NULL
                );
            """)
            self.sample_id = self._register(db, MIDTOWN)
            self.catalog_id = self._register(db, seed)

    @staticmethod
    def _register(db: sqlite3.Connection, path: Path) -> int:
        payload = json.dumps(json.loads(path.read_text(encoding="utf-8")), sort_keys=True)
        db.execute("INSERT OR IGNORE INTO catalogs(payload) VALUES (?)", (payload,))
        return db.execute("SELECT id FROM catalogs WHERE payload = ?", (payload,)).fetchone()[0]

    @contextmanager
    def connection(self):
        # FastAPI can run requests on different threads. Each transaction owns its connection.
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys = ON")
            with db:
                yield db
        finally:
            db.close()

    def provider(self, catalog_id: int, ferry: bool = False) -> LocalProvider:
        with self.connection() as db:
            row = db.execute("SELECT payload FROM catalogs WHERE id = ?", (catalog_id,)).fetchone()
        return LocalProvider(json.loads(row["payload"]), ferry)

    def remember_plan(self, trip: Trip, catalog_id: int) -> str:
        key = uuid4().hex
        with self.connection() as db:
            db.execute("INSERT INTO working_plans VALUES (?, ?, ?)", (key, catalog_id, TRIP_JSON.dump_json(trip)))
            db.execute("""DELETE FROM working_plans WHERE rowid <=
                          (SELECT rowid FROM working_plans ORDER BY rowid DESC LIMIT 1 OFFSET 128)""")
        return key

    def lookup_plan(self, key: str):
        with self.connection() as db:
            row = db.execute("SELECT snapshot, catalog_id FROM working_plans WHERE id = ?", (key,)).fetchone()
        if row:
            return TRIP_JSON.validate_json(row["snapshot"]), row["catalog_id"]
        return None

    def list_trips(self) -> list[SavedTrip]:
        with self.connection() as db:
            rows = db.execute("""
                SELECT id, name, start_date, end_date, total_cents, completed, stops,
                       selected_day, updated_at, revision
                FROM saved_trips ORDER BY updated_at DESC, id
            """).fetchall()
        return [SavedTrip(**row) for row in rows]

    def open_trip(self, key: str) -> tuple[SavedTrip, Trip, int]:
        with self.connection() as db:
            row = db.execute("SELECT * FROM saved_trips WHERE id = ?", (key,)).fetchone()
        if row is None:
            raise KeyError(key)
        return SavedTrip(**row), TRIP_JSON.validate_json(row["snapshot"]), row["catalog_id"]

    def save(self, trip: Trip, catalog_id: int, name: str, selected_day: int, *,
             key: str | None = None, revision: int | None = None) -> SavedTrip:
        if not 1 <= selected_day <= len(trip.days):
            raise ValueError("Choose a day in this trip.")
        record = SavedTrip(
            id=key if key is not None else uuid4().hex, name=name,
            start_date=trip.days[0].on, end_date=trip.days[-1].on,
            total_cents=trip.total_cents, completed=sum(d.completed for d in trip.days),
            stops=sum(len(d.schedule.legs) for d in trip.days), selected_day=selected_day,
            updated_at=datetime.now(timezone.utc), revision=(revision or 0) + 1,
        )
        params = record.model_dump(mode="json")
        params.update(catalog_id=catalog_id, snapshot=TRIP_JSON.dump_json(trip).decode(),
                      previous=revision)
        with self.connection() as db:
            if key is None:
                db.execute("""
                    INSERT INTO saved_trips
                        (id, name, start_date, end_date, total_cents, completed, stops,
                         selected_day, updated_at, revision, catalog_id, snapshot)
                    VALUES (:id, :name, :start_date, :end_date, :total_cents, :completed, :stops,
                            :selected_day, :updated_at, :revision, :catalog_id, :snapshot)
                """, params)
            else:
                result = db.execute("""
                    UPDATE saved_trips SET name=:name, start_date=:start_date, end_date=:end_date,
                        total_cents=:total_cents, completed=:completed, stops=:stops,
                        selected_day=:selected_day, updated_at=:updated_at, revision=:revision,
                        catalog_id=:catalog_id, snapshot=:snapshot
                    WHERE id=:id AND revision=:previous
                """, params)
                if not result.rowcount:
                    self._missing_or_stale(db, key)
        return record

    def delete(self, key: str, revision: int):
        with self.connection() as db:
            result = db.execute("DELETE FROM saved_trips WHERE id = ? AND revision = ?", (key, revision))
            if not result.rowcount:
                self._missing_or_stale(db, key)

    @staticmethod
    def _missing_or_stale(db: sqlite3.Connection, key: str):
        if db.execute("SELECT 1 FROM saved_trips WHERE id = ?", (key,)).fetchone():
            raise StaleRevision()
        raise KeyError(key)


@lru_cache
def get_store() -> TripStore:
    return TripStore(Path(os.environ.get("TRIPWISE_DB", DEFAULT_DATABASE)))
