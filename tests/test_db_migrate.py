import sqlite3

from app import config, db


def test_old_database_loses_unused_rows_and_columns():
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    old = sqlite3.connect(config.DB_PATH)
    old.executescript("""
        CREATE TABLE renders (id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT NOT NULL,
            job_id INTEGER NOT NULL, kind TEXT NOT NULL, path TEXT NOT NULL, frame_path TEXT,
            source_render INTEGER, structural INTEGER, hallucinations INTEGER, total INTEGER,
            notes TEXT, is_best INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL);
        INSERT INTO renders (project_id, job_id, kind, path, created_at) VALUES ('p', 1, 'image', 'a.jpg', 0);
        INSERT INTO renders (project_id, job_id, kind, path, created_at) VALUES ('p', 2, 'video', 'b.mp4', 0);
    """)
    old.commit()
    old.close()

    db.init()
    conn = sqlite3.connect(config.DB_PATH)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(renders)")}
    assert not {"kind", "frame_path", "source_render", "structural", "hallucinations", "total", "notes"} & cols
    assert [r[0] for r in conn.execute("SELECT path FROM renders")] == ["a.jpg"]
    # and new renders can be added without a kind
    assert db.add_render("p", 3, "c.jpg") > 0
