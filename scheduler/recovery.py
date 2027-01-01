"""Makes sure no job is lost when a message or a worker disappears."""

# After this long without progress, we assume the message was lost.
STUCK_AFTER = "2 minutes"


def resend_stuck_jobs(connection, dispatch):
    """Send a job again if no worker is making progress on it.

    This covers two cases: the message never reached a worker, or the worker
    crashed and its message is gone as well. Sending too often is harmless,
    because only one worker can claim a job.
    """
    rows = connection.execute(
        """
        UPDATE jobs SET dispatched_at = now()
        WHERE (status = 'DISPATCHED' OR (status = 'RUNNING' AND attempts < 3))
          AND greatest(dispatched_at, lease_until) < now() - %s::interval
        RETURNING job_id::text
        """,
        (STUCK_AFTER,),
    ).fetchall()
    for row in rows:
        dispatch.send({"job_id": row["job_id"]})
    return [row["job_id"] for row in rows]


def fail_crashed_jobs(connection, failed_jobs):
    """Mark a job FAILED when its third worker crashed, and report it."""
    # If sending fails, the transaction is undone and we try again next time.
    with connection.transaction():
        rows = connection.execute(
            """
            UPDATE jobs
            SET status = 'FAILED', finished_at = now(),
                error = 'The worker stopped responding on all 3 attempts'
            WHERE status = 'RUNNING' AND attempts >= 3 AND lease_until < now()
            RETURNING job_id::text
            """
        ).fetchall()
        for row in rows:
            failed_jobs.send({"job_id": row["job_id"]})
    return [row["job_id"] for row in rows]
