from scheduler.recovery import fail_crashed_jobs, resend_stuck_jobs
from scheduler.store import add_job, count_jobs, record_measurement
from standins.producer import make_message
from standins.worker import work_once


def add(db, **columns):
    """Add one job and set the given columns."""
    message = make_message("photo_resize", "low")
    add_job(db, message)
    for column, value in columns.items():
        db.execute(
            f"UPDATE jobs SET {column} = {value} WHERE job_id = %s",
            (message["job_id"],),
        )
    return message["job_id"]


def ago(seconds):
    return f"now() - interval '{seconds} seconds'"


def test_lost_message_is_sent_again_once(db, make_queue):
    dispatch = make_queue()
    lost = add(db, status="'DISPATCHED'", dispatched_at=ago(130))
    add(db, status="'DISPATCHED'", dispatched_at=ago(60))  # still fine
    assert resend_stuck_jobs(db, dispatch) == [lost]
    assert resend_stuck_jobs(db, dispatch) == []
    assert work_once(dispatch, db, wait=0, seconds=0) == lost


def test_crashed_worker_with_lost_message(db, make_queue):
    dispatch = make_queue()
    crashed = add(
        db, status="'RUNNING'", attempts=1, worker_id="'gone'",
        dispatched_at=ago(300), lease_until=ago(130),
    )
    assert resend_stuck_jobs(db, dispatch) == [crashed]
    assert work_once(dispatch, db, wait=0, seconds=0) == crashed
    assert count_jobs(db, "COMPLETED") == 1


def test_healthy_long_job_is_left_alone(db, make_queue):
    dispatch, failed = make_queue(), make_queue()
    add(
        db, status="'RUNNING'", attempts=3, dispatched_at=ago(600),
        lease_until="now() + interval '40 seconds'",
    )
    assert resend_stuck_jobs(db, dispatch) == []
    assert fail_crashed_jobs(db, failed) == []


def test_third_crash_fails_the_job_and_reports_it(db, make_queue):
    dispatch, failed = make_queue(), make_queue()
    job_id = add(
        db, status="'RUNNING'", attempts=3, dispatched_at=ago(300),
        lease_until=ago(1),
    )
    assert fail_crashed_jobs(db, failed) == [job_id]
    assert fail_crashed_jobs(db, failed) == []
    assert resend_stuck_jobs(db, dispatch) == []
    assert [message.json() for message in failed.receive()] == [{"job_id": job_id}]
    assert count_jobs(db, "FAILED") == 1


def test_two_workers_cannot_run_the_same_job(db, make_queue):
    dispatch = make_queue()
    job_id = add(
        db, status="'RUNNING'", attempts=1, worker_id="'other'",
        lease_until="now() + interval '40 seconds'",
    )
    dispatch.send({"job_id": job_id})
    assert work_once(dispatch, db, wait=0, seconds=0) is None
    assert count_jobs(db, "RUNNING") == 1


def test_measurement_is_saved(db):
    add(db)
    add(db, status="'RUNNING'")
    record_measurement(db, "adaptive", workers=2, desired=1)
    row = db.execute("SELECT * FROM measurements ORDER BY recorded_at DESC").fetchone()
    assert (row["waiting_jobs"], row["running_jobs"]) == (1, 1)
    assert (row["unfinished_seconds"], row["workers"]) == (4, 2)
