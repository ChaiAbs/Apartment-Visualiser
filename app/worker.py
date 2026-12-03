"""
The worker: a loop that takes the next queued job, runs it and records the result.

Run it on its own:      python -m app.worker --threads 2
or inside the web app:  RUN_WORKER_IN_PROCESS=1 (default; needed on free hosting)

Several copies (processes, containers or threads) can run at once: claiming a job
is a single locked update, so each job goes to exactly one of them.
"""

from __future__ import annotations

import argparse
import logging
import os
import socket
import threading
import time
import traceback

from app import db
from app.stages import STAGES, Job, Stopped

log = logging.getLogger("worker")
IDLE_SLEEP_S = 1.5
SWEEP_EVERY_S = 30
HEARTBEAT_EVERY_S = 20


def _keep_alive(job_id: int, worker_name: str, done: threading.Event) -> None:
    """Signal 'still working' while a long AI call blocks the job, so the sweeper leaves it alone."""
    while not done.wait(HEARTBEAT_EVERY_S):
        if not db.heartbeat(job_id, worker_name):
            log.warning("%s lost job %s", worker_name, job_id)
            return


def run_one(worker_name: str) -> bool:
    """Claim and run one job. Returns False if the queue was empty."""
    job = db.claim_job(worker_name)
    if not job:
        return False
    log.info("%s took job %s (%s)", worker_name, job["id"], job["stage"])
    done = threading.Event()
    threading.Thread(target=_keep_alive, args=(job["id"], worker_name, done), daemon=True).start()
    try:
        result = STAGES[job["stage"]](Job(job["id"], job["project_id"]))
        if db.finish_job(job["id"], "done", result=result, worker=worker_name) and result.get("then"):
            db.create_job(job["project_id"], job["user_id"], result["then"])   # e.g. prepare → render
    except Stopped:
        db.finish_job(job["id"], "stopped", worker=worker_name)
    except Exception as e:  # the job failed; the worker carries on
        log.error("job %s failed: %s\n%s", job["id"], e, traceback.format_exc())
        db.report(job["id"], message=f"Failed: {e}")
        if db.finish_job(job["id"], "failed", error=str(e)[:500], worker=worker_name) and job["stage"] == "prepare":
            db.update_project(job["project_id"], status="failed")
    finally:
        done.set()
    return True


def loop(worker_name: str, stop: threading.Event) -> None:
    last_sweep = 0.0
    while not stop.is_set():
        if time.time() - last_sweep > SWEEP_EVERY_S:
            requeued = db.sweep_stale_jobs()
            if requeued:
                log.warning("re-queued %s stale job(s)", requeued)
            last_sweep = time.time()
        try:
            if not run_one(worker_name):
                stop.wait(IDLE_SLEEP_S)
        except Exception:
            log.exception("worker loop error")
            stop.wait(5)


def start_threads(n: int, stop: threading.Event) -> list[threading.Thread]:
    base = f"{socket.gethostname()}:{os.getpid()}"
    threads = []
    for i in range(n):
        t = threading.Thread(target=loop, args=(f"{base}/{i}", stop), daemon=True, name=f"worker-{i}")
        t.start()
        threads.append(t)
    return threads


def main() -> None:
    parser = argparse.ArgumentParser(description="Run job workers")
    parser.add_argument("--threads", type=int, default=2)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    db.init()
    stop = threading.Event()
    threads = start_threads(args.threads, stop)
    log.info("%s worker thread(s) running. Ctrl+C to stop.", len(threads))
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        stop.set()


if __name__ == "__main__":
    main()
