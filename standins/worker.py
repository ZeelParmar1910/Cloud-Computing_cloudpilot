"""Pretends to be a worker: claims each job, waits, marks it COMPLETED.

Run from the project folder:  python -m standins.worker
With slower jobs (20 seconds): python -m standins.worker 20

Ctrl+C stops it at once, even in the middle of a job. That is how we test a
crash. Niraj's real worker replaces this. It leaves out file processing, job
errors and extending the claim, so keep jobs shorter than 60 seconds.
"""

import os
import sys
import time

from shared.database import connect
from shared.queues import Queue, connect_sqs

WORKER_ID = f"stand-in-{os.getpid()}"

# The claim from PROTOCOL.md: only one worker can win a job.
CLAIM = """
    UPDATE jobs
    SET status = 'RUNNING', worker_id = %s, attempts = attempts + 1,
        started_at = now(), lease_until = now() + interval '60 seconds'
    WHERE job_id = %s AND attempts < 3
      AND (status = 'DISPATCHED'
           OR (status = 'RUNNING' AND lease_until < now()))
    RETURNING job_type, priority, attempts
"""
# Save the result only if this worker still holds the claim.
FINISH = """
    UPDATE jobs SET status = 'COMPLETED', finished_at = now()
    WHERE job_id = %s AND worker_id = %s AND status = 'RUNNING'
"""


def work_once(dispatch, connection, wait=1, seconds=2):
    """Handle one message. Returns the job ID if a job was finished."""
    for message in dispatch.receive(most=1, wait=wait):
        job_id = message.json()["job_id"]
        job = connection.execute(CLAIM, (WORKER_ID, job_id)).fetchone()
        if job is None:
            status = connection.execute(
                "SELECT status FROM jobs WHERE job_id = %s", (job_id,)
            ).fetchone()
            # RUNNING elsewhere: leave the message, in case that worker crashes.
            if status is None or status["status"] != "RUNNING":
                dispatch.delete(message)
            return None
        print(
            f"running {job_id[:8]}  {job['priority']:<6} {job['job_type']}"
            f"  (attempt {job['attempts']})",
            flush=True,
        )
        time.sleep(seconds)
        connection.execute(FINISH, (job_id, WORKER_ID))
        dispatch.delete(message)
        print(f"   done {job_id[:8]}", flush=True)
        return job_id


def main():
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 2
    dispatch = Queue(connect_sqs(), "dispatch")
    with connect() as connection:
        print(f"{WORKER_ID} running, {seconds:g} seconds per job", flush=True)
        while True:
            work_once(dispatch, connection, seconds=seconds)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("worker stopped")
