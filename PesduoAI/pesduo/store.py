import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path

SCHEMA = """
BEGIN;
CREATE TABLE IF NOT EXISTS jobs (
 id TEXT PRIMARY KEY, kind TEXT NOT NULL, status TEXT NOT NULL
   CHECK(status IN ('queued','running','completed','failed')),
 stage TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0, total INTEGER NOT NULL,
 target TEXT, error TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS datasets (
 id TEXT PRIMARY KEY, parent_id TEXT REFERENCES datasets(id), name TEXT NOT NULL,
 mode TEXT NOT NULL, seed INTEGER NOT NULL, created_at TEXT NOT NULL,
 document TEXT NOT NULL CHECK(json_valid(document))
);
CREATE TABLE IF NOT EXISTS scenes (
 dataset_id TEXT NOT NULL REFERENCES datasets(id), sample_index INTEGER NOT NULL,
 document TEXT NOT NULL CHECK(json_valid(document)), PRIMARY KEY(dataset_id, sample_index)
);
CREATE TABLE IF NOT EXISTS runs (
 id TEXT PRIMARY KEY, dataset_id TEXT NOT NULL REFERENCES datasets(id),
 model_id TEXT NOT NULL, created_at TEXT NOT NULL, scorer_version TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS responses (
 run_id TEXT NOT NULL REFERENCES runs(id), question_id TEXT NOT NULL,
 ordinal INTEGER NOT NULL, document TEXT NOT NULL CHECK(json_valid(document)),
 PRIMARY KEY(run_id, question_id), UNIQUE(run_id, ordinal)
);
CREATE INDEX IF NOT EXISTS idx_runs_dataset ON runs(dataset_id);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
PRAGMA user_version=1;
COMMIT;
"""


def now():
    return datetime.now(UTC).isoformat()


class Store:
    def __init__(self, root: Path):
        self.root = root
        self.artifacts = root / "artifacts"
        self.artifacts.mkdir(parents=True, exist_ok=True)
        self.path = root / "pesduo.sqlite3"
        with closing(self.connect()) as db:
            db.execute("PRAGMA journal_mode=WAL")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                db.executescript(SCHEMA)
            elif version != 1:
                raise RuntimeError(f"Unsupported database schema {version}")

    def connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    @contextmanager
    def transaction(self):
        with closing(self.connect()) as db, db:
            yield db

    def rows(self, sql, args=()):
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute(sql, args)]

    def row(self, sql, args=()):
        return next(iter(self.rows(sql, args)), None)

    def recover_jobs(self):
        with self.transaction() as db:
            db.execute(
                """UPDATE jobs SET status='failed', stage='interrupted',
                error='The app stopped before this job completed.', updated_at=?
                WHERE status IN ('queued','running')""",
                (now(),),
            )

    def save_dataset(self, meta, scenes):
        with self.transaction() as db:
            db.execute(
                "INSERT INTO datasets VALUES (?,?,?,?,?,?,?)",
                (
                    meta["id"],
                    meta.get("parent_id"),
                    meta["name"],
                    meta["mode"],
                    meta["seed"],
                    meta["created_at"],
                    json.dumps(meta),
                ),
            )
            db.executemany(
                "INSERT INTO scenes VALUES (?,?,?)",
                ((meta["id"], scene["index"], json.dumps(scene)) for scene in scenes),
            )

    def datasets(self, limit=50, offset=0):
        return [
            json.loads(row["document"])
            for row in self.rows(
                "SELECT document FROM datasets ORDER BY created_at DESC LIMIT ? OFFSET ?",
                (limit, offset),
            )
        ]

    def dataset(self, dataset_id):
        row = self.row("SELECT document FROM datasets WHERE id=?", (dataset_id,))
        if row is None:
            return None
        meta = json.loads(row["document"])
        meta["scenes"] = [
            json.loads(scene["document"])
            for scene in self.rows(
                "SELECT document FROM scenes WHERE dataset_id=? ORDER BY sample_index",
                (dataset_id,),
            )
        ]
        return meta
