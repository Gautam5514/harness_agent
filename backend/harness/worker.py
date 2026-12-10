"""Queue worker: takes queued jobs from Postgres and runs them.

Run one or more:  python -m harness.worker
Several workers can run at once; each coach still gets one job at a time.
"""

import logging
import signal
import time

from . import env, monitoring
from .runner import Limits, run_job

log = logging.getLogger("harness")


def handle(storage, job, notify=None):
    """Run one claimed job and tell the coach (notify is set up in the Telegram step)."""
    coach_id = str(job["coach_id"])
    try:
        keys = storage.keys(coach_id)
    except Exception as error:  # e.g. master key missing: never crash the loop
        log.error("job %s: cannot load keys: %s", job["id"], type(error).__name__)
        storage.end_job(coach_id, job["id"], "failed", 0.0, "keys",
                        message="We couldn't read your API key. Please add it again in Settings.")
        return None
    result = run_job(storage, coach_id, job["kind"], storage.profile(coach_id), keys,
                     limits=Limits(daily_usd=storage.daily_limit(coach_id)),
                     job_id=job["id"], **(job["args"] or {}))
    if notify:
        try:
            notify(job, result)
        except Exception as error:
            log.warning("job %s: notify failed: %s", job["id"], type(error).__name__)
    return result


def sweep(storage):
    """Once a minute: put crashed jobs back in the queue, start due weekly briefs,
    and tell Sentry the worker is alive."""
    for task in ("requeue_stuck", "enqueue_due_briefs"):
        try:
            result = getattr(storage, task)()
            if task == "enqueue_due_briefs" and result:
                log.info("queued %d weekly brief(s)", len(result))
        except Exception as error:  # a DB hiccup must not stop the worker
            log.error("%s failed: %s", task, type(error).__name__)
    try:
        monitoring.checkin()
    except Exception:
        pass


def run_forever(storage, notify=None, idle_seconds=2.0):
    stop = []
    signal.signal(signal.SIGTERM, lambda *_: stop.append(1))
    last_sweep = 0.0
    while not stop:
        if time.monotonic() - last_sweep > 60:
            last_sweep = time.monotonic()
            sweep(storage)
        job = storage.claim_next()
        if job is None:
            time.sleep(idle_seconds)
            continue
        log.info("job %s (%s) for coach %s", job["id"], job["kind"], job["coach_id"])
        handle(storage, job, notify)


def main():
    env.load()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    monitoring.setup("worker")
    from .db import pool
    from .files import Files
    from .bot import make_notifier
    from .storage.postgres import PostgresStorage
    connections = pool()
    try:
        storage = PostgresStorage(connections, Files())
        run_forever(storage, notify=make_notifier(storage))
    finally:
        connections.close()


if __name__ == "__main__":
    main()
