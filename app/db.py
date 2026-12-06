"""
SQLite storage: users, projects, jobs and renders.

SQLite keeps the app free to host. The schema and the queries are plain SQL, so
moving to Postgres means changing the connection, plus `FOR UPDATE SKIP LOCKED`
in `claim_job` (see the comment there).
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager

from app import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id          TEXT PRIMARY KEY,
    created_at  REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS projects (
    id            TEXT PRIMARY KEY,
    user_id       TEXT NOT NULL REFERENCES users(id),
    name          TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'preparing',   -- preparing | ready | failed
    plan_source   TEXT,                                -- vector | raster
    specs         TEXT,                                -- JSON: geometry, finishes, brand
    picked_render INTEGER,
    version       INTEGER NOT NULL DEFAULT 1,          -- optimistic locking
    created_at    REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS jobs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id      TEXT NOT NULL REFERENCES projects(id),
    user_id         TEXT NOT NULL,
    stage           TEXT NOT NULL,                     -- prepare | render | regenerate
    target_render   INTEGER,                           -- regenerate: the render being replaced
    status          TEXT NOT NULL DEFAULT 'queued',    -- queued | running | done | failed | stopped
    progress        INTEGER NOT NULL DEFAULT 0,
    message         TEXT NOT NULL DEFAULT '',
    log             TEXT NOT NULL DEFAULT '',
    stop_requested  INTEGER NOT NULL DEFAULT 0,
    attempts        INTEGER NOT NULL DEFAULT 0,
    error           TEXT,
    result          TEXT,
    worker          TEXT,
    created_at      REAL NOT NULL,
    started_at      REAL,
    heartbeat_at    REAL,
    finished_at     REAL
);
CREATE INDEX IF NOT EXISTS jobs_queue ON jobs(status, created_at);

CREATE TABLE IF NOT EXISTS renders (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id      TEXT NOT NULL REFERENCES projects(id),
    job_id          INTEGER NOT NULL REFERENCES jobs(id),
    path            TEXT NOT NULL,
    checks          TEXT,                              -- JSON: code checks (walls kept, invented, floor ΔE, brand kept)
    ai_path         TEXT,                              -- the model's raw output, before the real walls go back on
    plain_path      TEXT,                              -- the final image without room labels
    is_best         INTEGER NOT NULL DEFAULT 0,
    created_at      REAL NOT NULL
);
"""

_init_lock = threading.Lock()
_initialised = False


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(config.DB_PATH, timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=10000")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def tx(immediate: bool = False):
    """One transaction. `immediate` takes the write lock up front (used when claiming jobs)."""
    init()
    conn = connect()
    try:
        conn.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
        yield conn
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


def init() -> None:
    global _initialised
    if _initialised:
        return
    with _init_lock:
        if _initialised:
            return
        config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        conn = connect()
        conn.executescript(SCHEMA)
        for table, col in (("renders", "checks"), ("renders", "ai_path"), ("renders", "plain_path")):
            cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
            if col not in cols:   # databases made before these columns existed
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} TEXT")
        # the AI video feature was removed: drop its rows and columns from older databases
        cols = {r[1] for r in conn.execute("PRAGMA table_info(renders)")}
        if "kind" in cols:
            conn.execute("DELETE FROM renders WHERE kind != 'image'")
        # scores now live only in `checks`, and the flagged layer is no longer shown
        for col in ("kind", "frame_path", "source_render", "structural", "hallucinations", "total", "notes", "diff_path"):
            if col in cols:
                conn.execute(f"ALTER TABLE renders DROP COLUMN {col}")
        if "target_render" not in {r[1] for r in conn.execute("PRAGMA table_info(jobs)")}:
            conn.execute("ALTER TABLE jobs ADD COLUMN target_render INTEGER")
        # copying another project's style was removed
        if "style_from" in {r[1] for r in conn.execute("PRAGMA table_info(projects)")}:
            conn.execute("ALTER TABLE projects DROP COLUMN style_from")
        conn.commit()
        conn.close()
        _initialised = True


def row(r: sqlite3.Row | None) -> dict | None:
    if r is None:
        return None
    d = dict(r)
    for key in ("specs", "result", "checks"):
        if d.get(key):
            d[key] = json.loads(d[key])
    return d


# ── users ────────────────────────────────────────────────────────────────────

def ensure_user(user_id: str | None) -> str:
    with tx() as c:
        if user_id and c.execute("SELECT 1 FROM users WHERE id=?", (user_id,)).fetchone():
            return user_id
        user_id = user_id or uuid.uuid4().hex
        c.execute("INSERT OR IGNORE INTO users(id, created_at) VALUES(?, ?)", (user_id, time.time()))
        return user_id


# ── projects ─────────────────────────────────────────────────────────────────

def create_project(user_id: str, name: str) -> str:
    pid = uuid.uuid4().hex[:12]
    with tx() as c:
        c.execute("INSERT INTO projects(id, user_id, name, created_at) VALUES(?,?,?,?)",
                  (pid, user_id, name, time.time()))
    return pid


def get_project(pid: str, user_id: str | None = None) -> dict | None:
    with tx() as c:
        q, args = "SELECT * FROM projects WHERE id=?", [pid]
        if user_id is not None:
            q += " AND user_id=?"
            args.append(user_id)
        return row(c.execute(q, args).fetchone())


def list_projects(user_id: str) -> list[dict]:
    with tx() as c:
        rows = c.execute("SELECT * FROM projects WHERE user_id=? ORDER BY created_at DESC", (user_id,))
        return [row(r) for r in rows]


def delete_project(pid: str) -> None:
    """Only for an upload that was refused: it has no jobs or renders yet."""
    with tx() as c:
        c.execute("DELETE FROM projects WHERE id=?", (pid,))


def update_project(pid: str, **fields) -> None:
    if "specs" in fields and not isinstance(fields["specs"], str):
        fields["specs"] = json.dumps(fields["specs"])
    cols = ", ".join(f"{k}=?" for k in fields)
    with tx() as c:
        c.execute(f"UPDATE projects SET {cols}, version=version+1 WHERE id=?", (*fields.values(), pid))


def pick_render(pid: str, render_id: int, expected_version: int) -> bool:
    """
    Choose the render to use (the best-scoring one, unless the user overrules it).
    Only succeeds if nobody changed the project since the caller loaded it
    (same version number). Returns False on a conflict → the API answers 409.
    """
    with tx() as c:
        cur = c.execute(
            "UPDATE projects SET picked_render=?, version=version+1 WHERE id=? AND version=?",
            (render_id, pid, expected_version),
        )
        return cur.rowcount == 1


# ── jobs ─────────────────────────────────────────────────────────────────────

ACTIVE = ("queued", "running")


def create_job(pid: str, user_id: str, stage: str, target_render: int | None = None) -> int | None:
    """
    Queue a job. None if it clashes with one already queued or running:
    prepare and render need the project to themselves; regenerates can queue up behind
    each other (one per render), and the worker runs a project's jobs one at a time.
    """
    with tx(immediate=True) as c:
        if stage == "regenerate":
            busy = c.execute(
                "SELECT 1 FROM jobs WHERE project_id=? AND status IN ('queued','running') "
                "AND (stage != 'regenerate' OR target_render=?)", (pid, target_render)
            ).fetchone()
        else:
            busy = c.execute(
                "SELECT 1 FROM jobs WHERE project_id=? AND status IN ('queued','running')", (pid,)
            ).fetchone()
        if busy:
            return None
        cur = c.execute(
            "INSERT INTO jobs(project_id, user_id, stage, target_render, created_at) VALUES(?,?,?,?,?)",
            (pid, user_id, stage, target_render, time.time()),
        )
        return cur.lastrowid


def get_job(job_id: int, user_id: str | None = None) -> dict | None:
    with tx() as c:
        q, args = "SELECT * FROM jobs WHERE id=?", [job_id]
        if user_id is not None:
            q += " AND user_id=?"
            args.append(user_id)
        return row(c.execute(q, args).fetchone())


def project_jobs(pid: str) -> list[dict]:
    with tx() as c:
        return [row(r) for r in c.execute(
            "SELECT * FROM jobs WHERE project_id=? ORDER BY id DESC", (pid,))]


def claim_job(worker: str) -> dict | None:
    """
    Take the oldest queued job, safely.

    BEGIN IMMEDIATE holds SQLite's write lock while we read and update, so two
    workers can never take the same row. On Postgres the same step is:
        UPDATE jobs SET status='running' WHERE id = (
          SELECT id FROM jobs WHERE status='queued' ORDER BY created_at
          LIMIT 1 FOR UPDATE SKIP LOCKED) RETURNING *;
    """
    now = time.time()
    with tx(immediate=True) as c:
        # skip projects that already have a job running: their jobs share files, so they go in turn
        r = c.execute(
            "SELECT id FROM jobs j WHERE status='queued' AND NOT EXISTS ("
            "  SELECT 1 FROM jobs r WHERE r.project_id=j.project_id AND r.status='running') "
            "ORDER BY created_at, id LIMIT 1"
        ).fetchone()
        if not r:
            return None
        cur = c.execute(
            "UPDATE jobs SET status='running', worker=?, attempts=attempts+1, "
            "started_at=?, heartbeat_at=? WHERE id=? AND status='queued'",
            (worker, now, now, r["id"]),
        )
        if cur.rowcount != 1:
            return None
        return row(c.execute("SELECT * FROM jobs WHERE id=?", (r["id"],)).fetchone())


def report(job_id: int, progress: int | None = None, message: str | None = None) -> bool:
    """Update progress (also a heartbeat). Returns True if a stop was requested."""
    with tx() as c:
        sets, args = ["heartbeat_at=?"], [time.time()]
        if progress is not None:
            sets.append("progress=MAX(progress, ?)")
            args.append(int(progress))
        if message:
            sets.append("message=?")
            args.append(message[:300])
            sets.append("log=substr(log || ? || char(10), -6000)")
            args.append(message[:300])
        c.execute(f"UPDATE jobs SET {', '.join(sets)} WHERE id=?", (*args, job_id))
        return bool(c.execute("SELECT stop_requested FROM jobs WHERE id=?", (job_id,)).fetchone()[0])


def heartbeat(job_id: int, worker: str) -> bool:
    """'Still working on it.' False if this worker no longer owns the job."""
    with tx() as c:
        cur = c.execute(
            "UPDATE jobs SET heartbeat_at=? WHERE id=? AND worker=? AND status='running'",
            (time.time(), job_id, worker),
        )
        return cur.rowcount == 1


def finish_job(job_id: int, status: str, result: dict | None = None, error: str | None = None,
               worker: str | None = None) -> bool:
    """
    Record the outcome. With `worker`, only succeeds if that worker still owns the job,
    so a worker that was presumed dead can't overwrite the result of the retry.
    """
    q = ("UPDATE jobs SET status=?, result=?, error=?, finished_at=?, "
         "progress=CASE WHEN ?='done' THEN 100 ELSE progress END WHERE id=?")
    args = [status, json.dumps(result) if result else None, error, time.time(), status, job_id]
    if worker is not None:
        q += " AND worker=? AND status='running'"
        args.append(worker)
    with tx() as c:
        return c.execute(q, args).rowcount == 1


def request_stop(job_id: int) -> None:
    with tx() as c:
        c.execute("UPDATE jobs SET stop_requested=1 WHERE id=?", (job_id,))
        c.execute("UPDATE jobs SET status='stopped', finished_at=? WHERE id=? AND status='queued'",
                  (time.time(), job_id))


def sweep_stale_jobs() -> int:
    """
    Recover jobs whose worker went quiet (crash, redeploy).
    Retry them if attempts are left, otherwise mark them failed.
    """
    cutoff = time.time() - config.JOB_STALE_AFTER_S
    with tx(immediate=True) as c:
        c.execute(
            "UPDATE jobs SET status='failed', error='Worker stopped responding', finished_at=? "
            "WHERE status='running' AND heartbeat_at < ? AND attempts >= ?",
            (time.time(), cutoff, config.JOB_MAX_ATTEMPTS),
        )
        cur = c.execute(
            "UPDATE jobs SET status='queued', worker=NULL, message='Retrying after a worker stopped' "
            "WHERE status='running' AND heartbeat_at < ? AND attempts < ?",
            (cutoff, config.JOB_MAX_ATTEMPTS),
        )
        return cur.rowcount


# ── renders ──────────────────────────────────────────────────────────────────

def add_render(pid: str, job_id: int, path: str, **fields) -> int:
    cols = ["project_id", "job_id", "path", "created_at", *fields]
    vals = [pid, job_id, path, time.time(), *fields.values()]
    with tx() as c:
        cur = c.execute(f"INSERT INTO renders({', '.join(cols)}) VALUES({', '.join('?' * len(cols))})", vals)
        return cur.lastrowid


def project_renders(pid: str) -> list[dict]:
    with tx() as c:
        return [row(r) for r in c.execute(
            "SELECT * FROM renders WHERE project_id=? ORDER BY id DESC", (pid,))]


def replace_render(render_id: int, path: str, **fields) -> None:
    """Swap a render's images and checks in place: same id, same batch, same spot on screen."""
    cols = ", ".join(f"{k}=?" for k in ("path", *fields))
    with tx() as c:
        c.execute(f"UPDATE renders SET {cols} WHERE id=?", (path, *fields.values(), render_id))


def regenerations_used(pid: str) -> dict[int, int]:
    """How many times each render has been remade, or is queued to be."""
    with tx() as c:
        return {r[0]: r[1] for r in c.execute(
            "SELECT target_render, COUNT(*) FROM jobs WHERE project_id=? AND stage='regenerate' "
            "AND status IN ('queued','running','done') GROUP BY target_render", (pid,))}


def get_render(render_id: int) -> dict | None:
    with tx() as c:
        return row(c.execute("SELECT * FROM renders WHERE id=?", (render_id,)).fetchone())
