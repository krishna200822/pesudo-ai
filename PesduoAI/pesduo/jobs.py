import logging
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore
from uuid import uuid4

from .store import now

logger = logging.getLogger("pesduo.jobs")


class JobError(ValueError):
    """A bounded job failure whose message is suitable for the local UI."""


class Jobs:
    def __init__(self, store):
        self.store = store
        self.store.recover_jobs()
        self.queue = ThreadPoolExecutor(max_workers=1, thread_name_prefix="pesduo")
        self.slots = BoundedSemaphore(6)

    def close(self):
        self.queue.shutdown(wait=True)

    def progress(self, job_id, stage, done):
        with self.store.transaction() as db:
            db.execute(
                "UPDATE jobs SET stage=?,done=?,updated_at=? WHERE id=?",
                (stage, done, now(), job_id),
            )

    def submit(self, kind, target, total, work):
        if not self.slots.acquire(blocking=False):
            raise JobError("The local job queue is full. Wait for an existing job to finish.")
        job_id = str(uuid4())
        try:
            timestamp = now()
            with self.store.transaction() as db:
                db.execute(
                    "INSERT INTO jobs VALUES (?,?, 'queued','queued',0,?,?,NULL,?,?)",
                    (job_id, kind, total, target, timestamp, timestamp),
                )
            self.queue.submit(self._run, job_id, work)
        except Exception:
            self.slots.release()
            raise
        return self.get(job_id)

    def get(self, job_id):
        return self.store.row("SELECT * FROM jobs WHERE id=?", (job_id,))

    def _run(self, job_id, work):
        try:
            with self.store.transaction() as db:
                db.execute(
                    "UPDATE jobs SET status='running',stage='starting',updated_at=? WHERE id=?",
                    (now(), job_id),
                )
            work(lambda stage, done: self.progress(job_id, stage, done))
            with self.store.transaction() as db:
                db.execute(
                    "UPDATE jobs SET status='completed',stage='complete',done=total,updated_at=? "
                    "WHERE id=?",
                    (now(), job_id),
                )
        except Exception as exc:
            logger.error("Job %s failed (%s)", job_id, type(exc).__name__)
            message = str(exc) if isinstance(exc, JobError) else "The operation failed."
            with self.store.transaction() as db:
                db.execute(
                    "UPDATE jobs SET status='failed',stage='failed',error=?,updated_at=? WHERE id=?",
                    (message, now(), job_id),
                )
        finally:
            self.slots.release()
