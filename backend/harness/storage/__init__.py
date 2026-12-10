"""Where jobs, reports, findings and spend are kept.

`Storage` is the interface the runner needs. Phase 0 ships an in-memory version
for tests and local runs; Phase 1 adds Postgres with the same methods. Every
method takes coach_id first, so nothing can be read without saying whose it is.
"""

import datetime as dt
import itertools
import threading
from typing import Protocol


class Busy(RuntimeError):
    """This coach already has a job running."""


class Storage(Protocol):
    def begin_job(self, coach_id: str, kind: str) -> int: ...
    def end_job(self, coach_id: str, job_id: int, status: str, cost_usd: float,
                error: str = "", message: str = "") -> None: ...
    def seen_keys(self, coach_id: str) -> set: ...
    def save_report(self, coach_id: str, job_id: int, report) -> int: ...
    def reports(self, coach_id: str) -> list: ...
    def spend_on(self, coach_id: str, day: dt.date) -> float: ...


class MemoryStorage:
    """Thread-safe, in-process. Good for tests and the local CLI."""

    def __init__(self):
        self._lock = threading.Lock()
        self._ids = itertools.count(1)
        self.jobs = {}       # job_id -> dict
        self._reports = {}   # coach_id -> [ (id, report) ]
        self._seen = {}      # coach_id -> set of finding keys
        self._spend = {}     # (coach_id, date) -> usd

    def begin_job(self, coach_id, kind):
        with self._lock:
            if any(j["coach_id"] == coach_id and j["status"] == "running"
                   for j in self.jobs.values()):
                raise Busy("A research job is already running. You'll get the result soon.")
            job_id = next(self._ids)
            self.jobs[job_id] = {"coach_id": coach_id, "kind": kind, "status": "running",
                                 "cost_usd": 0.0, "error": "", "day": dt.datetime.now(dt.timezone.utc).date()}
            return job_id

    def end_job(self, coach_id, job_id, status, cost_usd, error="", message=""):
        with self._lock:
            job = self.jobs[job_id]
            if job["coach_id"] != coach_id:
                raise PermissionError("Job belongs to another coach.")
            job.update(status=status, cost_usd=cost_usd, error=error, message=message)
            key = (coach_id, job["day"])
            self._spend[key] = self._spend.get(key, 0.0) + cost_usd

    def seen_keys(self, coach_id):
        with self._lock:
            return set(self._seen.get(coach_id, set()))

    def save_report(self, coach_id, job_id, report):
        with self._lock:
            if self.jobs[job_id]["coach_id"] != coach_id:
                raise PermissionError("Job belongs to another coach.")
            report_id = next(self._ids)
            self._reports.setdefault(coach_id, []).append((report_id, report))
            self._seen.setdefault(coach_id, set()).update(f["key"] for f in report.findings)
            return report_id

    def reports(self, coach_id):
        with self._lock:
            return [r for _, r in self._reports.get(coach_id, [])]

    def spend_on(self, coach_id, day):
        with self._lock:
            return self._spend.get((coach_id, day), 0.0)
