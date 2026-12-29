"""Pretends to be a worker: claims each job, waits 2 seconds, marks it COMPLETED.

Run from the project folder:  python -m standins.worker
Stop it with Ctrl+C. Niraj's real worker replaces this. It leaves out file
processing, retries and extending the claim.
"""

import time

from shared.database import connect
from shared.queues import Queue, connect_sqs

# The claim from PROTOCOL.md: only one worker can win a job.
CLAIM = """
    UPDATE jobs
    SET status = 'RUNNING', worker_id = 'stand-in', attempts = attempts + 1,
        started_at = now(), lease_until = now() + interval '60 seconds'
    WHERE job_id = %s AND attempts < 3
      AND (status = 'DISPATCHED'
           OR (status = 'RUNNING' AND lease_until < now()))
    RETURNING job_type, priority
"""
FINISH = "UPDATE jobs SET status = 'COMPLETED', finished_at = now() WHERE job_id = %s"


def work_once(dispatch, connection, wait=1, seconds=2):
    """Handle one message. Returns the job ID if a job was finished."""
    for message in dispatch.receive(most=1, wait=wait):
        job_id = message.json()["job_id"]
        job = connection.execute(CLAIM, (job_id,)).fetchone()
        if job:
            print(
                f"running {job_id[:8]}  {job['priority']:<6} {job['job_type']}",
                flush=True,
            )
            time.sleep(seconds)
            connection.execute(FINISH, (job_id,))
        dispatch.delete(message)
        return job_id if job else None


def main():
    dispatch = Queue(connect_sqs(), "dispatch")
    with connect() as connection:
        print("stand-in worker running", flush=True)
        while True:
            work_once(dispatch, connection)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("worker stopped")
