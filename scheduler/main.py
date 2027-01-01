"""The scheduler: intake queue -> database -> dispatch queue.

Run from the project folder:  python -m scheduler.main
Stop it with Ctrl+C.

Settings (environment variables):
  SCHEDULER_ALGORITHM  fcfs, priority, sjf or adaptive (default: adaptive)
  WORKERS              how many workers are running (default: 1)
"""

import json
import os
import time

import psycopg

from scheduler.algorithms import ALGORITHMS
from scheduler.recovery import fail_crashed_jobs, resend_stuck_jobs
from scheduler.scaling import WorkerScaler
from scheduler.store import (
    add_job,
    count_jobs,
    dispatch_next,
    record_measurement,
    unfinished_seconds,
)
from shared.database import connect, create_tables
from shared.queues import Queue, connect_sqs

MEASURE_EVERY = 30  # seconds


def take_new_jobs(intake, connection, wait=0):
    """Move every message from the intake queue into the database."""
    added = 0
    while messages := intake.receive(wait=wait):
        for message in messages:
            try:
                added += add_job(connection, message.json())
            except (json.JSONDecodeError, KeyError, TypeError, psycopg.DataError,
                    psycopg.IntegrityError) as problem:
                print(f"ignored a broken message: {problem!r}", flush=True)
            # Delete only now. If we crash before this line, SQS sends the
            # message again, and add_job ignores a job we already have.
            intake.delete(message)
        wait = 0
    return added


def free_places(connection, workers):
    """How many jobs we may dispatch: idle workers + 1, minus those on the way."""
    idle = max(workers - count_jobs(connection, "RUNNING"), 0)
    return idle + 1 - count_jobs(connection, "DISPATCHED")


def send_jobs(dispatch, connection, algorithm, workers):
    """Send the best waiting jobs to the workers."""
    sent = []
    while free_places(connection, workers) > 0:
        job = dispatch_next(connection, algorithm, workers)
        if job is None:
            break
        dispatch.send({"job_id": job.job_id})
        sent.append(job)
    return sent


def main():
    algorithm = os.environ.get("SCHEDULER_ALGORITHM", "adaptive")
    workers = int(os.environ.get("WORKERS", "1"))
    if algorithm not in ALGORITHMS:
        raise SystemExit(f"Unknown algorithm {algorithm!r}. Use: {', '.join(ALGORITHMS)}")

    sqs = connect_sqs()
    intake, dispatch = Queue(sqs, "intake"), Queue(sqs, "dispatch")
    failed_jobs = Queue(sqs, "failed-jobs")
    scaler, next_measurement = WorkerScaler(workers), 0.0
    with connect() as connection:
        create_tables(connection)
        print(f"scheduler running: {algorithm}, {workers} worker(s)", flush=True)
        while True:
            added = take_new_jobs(intake, connection, wait=1)
            if added:
                print(f"received {added} new job(s)", flush=True)
            for job_id in resend_stuck_jobs(connection, dispatch):
                print(f"sent again {job_id[:8]}", flush=True)
            for job_id in fail_crashed_jobs(connection, failed_jobs):
                print(f"FAILED     {job_id[:8]}  after 3 crashes", flush=True)
            for job in send_jobs(dispatch, connection, algorithm, workers):
                print(
                    f"dispatched {job.job_id[:8]}  {job.priority:<6} "
                    f"{job.estimated_seconds:>4.0f} s",
                    flush=True,
                )
            if time.monotonic() >= next_measurement:
                next_measurement = time.monotonic() + MEASURE_EVERY
                # Step 6 will send this number to AWS. For now we only save it.
                desired = scaler.update(unfinished_seconds(connection))
                record_measurement(connection, algorithm, workers, desired)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("scheduler stopped")
