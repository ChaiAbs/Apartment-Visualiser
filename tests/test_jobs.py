import threading
import time

from app import config, db


def _project():
    uid = db.ensure_user(None)
    return uid, db.create_project(uid, "test")


def test_each_job_is_claimed_exactly_once_by_parallel_workers():
    uid = db.ensure_user(None)
    for i in range(30):
        pid = db.create_project(uid, f"p{i}")
        db.create_job(pid, uid, "render")

    claimed, lock = [], threading.Lock()

    def worker(name):
        while (job := db.claim_job(name)) is not None:
            with lock:
                claimed.append(job["id"])

    threads = [threading.Thread(target=worker, args=(f"w{i}",)) for i in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(claimed) == 30 and len(set(claimed)) == 30


def test_one_active_job_per_project():
    uid, pid = _project()
    assert db.create_job(pid, uid, "render") is not None
    assert db.create_job(pid, uid, "render") is None


def test_stop_flag_reaches_the_worker():
    uid, pid = _project()
    jid = db.create_job(pid, uid, "render")
    db.claim_job("w")
    assert db.report(jid, 10, "working") is False
    db.request_stop(jid)
    assert db.report(jid, 20) is True


def test_stopping_a_queued_job_cancels_it():
    uid, pid = _project()
    jid = db.create_job(pid, uid, "render")
    db.request_stop(jid)
    assert db.get_job(jid)["status"] == "stopped"


def test_stale_job_is_requeued_then_failed(monkeypatch):
    monkeypatch.setattr(config, "JOB_STALE_AFTER_S", 0)
    monkeypatch.setattr(config, "JOB_MAX_ATTEMPTS", 2)
    uid, pid = _project()
    jid = db.create_job(pid, uid, "render")

    db.claim_job("crashed-worker")
    time.sleep(0.01)
    assert db.sweep_stale_jobs() == 1
    assert db.get_job(jid)["status"] == "queued"

    db.claim_job("crashed-again")
    time.sleep(0.01)
    db.sweep_stale_jobs()
    assert db.get_job(jid)["status"] == "failed"


def test_pick_render_uses_version_check():
    uid, pid = _project()
    jid = db.create_job(pid, uid, "render")
    r1 = db.add_render(pid, jid, "image", "a.jpg")
    r2 = db.add_render(pid, jid, "image", "b.jpg")
    v = db.get_project(pid)["version"]

    assert db.pick_render(pid, r1, v) is True          # Alice saves
    assert db.pick_render(pid, r2, v) is False         # Bob saves from the old version → conflict
    assert db.get_project(pid)["picked_render"] == r1  # Alice's choice survives


def test_heartbeat_keeps_a_long_job_from_being_swept(monkeypatch):
    monkeypatch.setattr(config, "JOB_STALE_AFTER_S", 0.05)
    uid, pid = _project()
    jid = db.create_job(pid, uid, "render")
    db.claim_job("w1")
    time.sleep(0.1)
    assert db.heartbeat(jid, "w1") is True
    monkeypatch.setattr(config, "JOB_STALE_AFTER_S", 5)
    assert db.sweep_stale_jobs() == 0
    assert db.get_job(jid)["status"] == "running"


def test_worker_presumed_dead_cannot_overwrite_the_retry(monkeypatch):
    monkeypatch.setattr(config, "JOB_STALE_AFTER_S", 0)
    uid, pid = _project()
    jid = db.create_job(pid, uid, "render")
    db.claim_job("slow-worker")
    time.sleep(0.01)
    db.sweep_stale_jobs()                      # slow-worker looked dead → job re-queued
    db.claim_job("second-worker")
    assert db.heartbeat(jid, "slow-worker") is False
    assert db.finish_job(jid, "failed", error="late", worker="slow-worker") is False
    assert db.finish_job(jid, "done", worker="second-worker") is True
    assert db.get_job(jid)["status"] == "done"
