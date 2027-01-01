"""Everything the scheduler reads from or writes to the database."""

from psycopg.types.json import Jsonb

from scheduler.algorithms import Job, choose_next

# Expected seconds for each job type, until we have real measurements.
ESTIMATES = {"photo_resize": 2, "invoice_ocr": 8, "video_compress": 25}


def add_job(connection, message):
    """Save a new job as QUEUED. Returns False if we already have it."""
    result = connection.execute(
        """
        INSERT INTO jobs
            (job_id, job_type, priority, payload, estimated_seconds, submitted_at)
        VALUES (%s, %s, %s, %s, %s, %s)
        ON CONFLICT (job_id) DO NOTHING
        """,
        (
            message["job_id"],
            message["job_type"],
            message["priority"],
            Jsonb(message["payload"]),
            ESTIMATES[message["job_type"]],
            message["submitted_at"],
        ),
    )
    return result.rowcount == 1


def waiting_jobs(connection):
    """All QUEUED jobs, in the form the algorithms expect."""
    rows = connection.execute(
        """
        SELECT job_id::text, priority, estimated_seconds,
               extract(epoch FROM queued_at)::float8 AS queued_at
        FROM jobs WHERE status = 'QUEUED'
        """
    )
    return [Job(**row) for row in rows]


def database_time(connection):
    """The database clock, so every server agrees on how long a job has waited."""
    row = connection.execute("SELECT extract(epoch FROM now())::float8 AS now")
    return row.fetchone()["now"]


def mark_dispatched(connection, job_id):
    """QUEUED -> DISPATCHED. Returns False if the job was no longer QUEUED."""
    result = connection.execute(
        """
        UPDATE jobs SET status = 'DISPATCHED', dispatched_at = now()
        WHERE job_id = %s AND status = 'QUEUED'
        """,
        (job_id,),
    )
    return result.rowcount == 1


def unfinished_seconds(connection):
    """Estimated work that is not finished yet. scaling.py needs this number."""
    row = connection.execute(
        """
        SELECT coalesce(sum(estimated_seconds), 0) AS seconds
        FROM jobs WHERE status IN ('QUEUED', 'DISPATCHED', 'RUNNING')
        """
    )
    return row.fetchone()["seconds"]


def dispatch_next(connection, algorithm, workers):
    """Choose the best waiting job and mark it DISPATCHED. None if none wait."""
    job = choose_next(
        algorithm, waiting_jobs(connection), database_time(connection), workers
    )
    if job is None or not mark_dispatched(connection, job.job_id):
        return None
    return job


def count_jobs(connection, status):
    row = connection.execute(
        "SELECT count(*) AS number FROM jobs WHERE status = %s", (status,)
    )
    return row.fetchone()["number"]


def record_measurement(connection, algorithm, workers, desired):
    """Save one row for the dashboard and the experiments."""
    connection.execute(
        """
        INSERT INTO measurements
            (algorithm, waiting_jobs, running_jobs, unfinished_seconds,
             workers, desired_workers)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (
            algorithm,
            count_jobs(connection, "QUEUED") + count_jobs(connection, "DISPATCHED"),
            count_jobs(connection, "RUNNING"),
            unfinished_seconds(connection),
            workers,
            desired,
        ),
    )
