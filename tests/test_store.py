from uuid import uuid4

import psycopg
import pytest

from scheduler import store
from shared.database import connect, create_tables


@pytest.fixture
def db():
    """A clean jobs table. Every change is undone after the test."""
    try:
        connection = connect()
    except psycopg.OperationalError:
        pytest.skip("database is not running: docker compose up -d --wait")
    with connection:
        create_tables(connection)
        with connection.transaction(force_rollback=True):
            connection.execute("DELETE FROM jobs")
            yield connection


def message(job_type="photo_resize", priority="medium"):
    job_id = str(uuid4())
    return {
        "schema_version": 1,
        "job_id": job_id,
        "job_type": job_type,
        "priority": priority,
        "payload": {"input_key": f"uploads/{job_id}/file"},
        "submitted_at": "2027-01-05T10:15:00Z",
    }


def test_new_job_is_waiting(db):
    new = message("invoice_ocr", "high")
    assert store.add_job(db, new)
    [job] = store.waiting_jobs(db)
    assert (job.job_id, job.priority, job.estimated_seconds) == (new["job_id"], "high", 8)


def test_same_message_twice_adds_one_job(db):
    new = message()
    assert store.add_job(db, new)
    assert not store.add_job(db, new)
    assert len(store.waiting_jobs(db)) == 1


def test_job_can_be_dispatched_only_once(db):
    new = message()
    store.add_job(db, new)
    assert store.mark_dispatched(db, new["job_id"])
    assert not store.mark_dispatched(db, new["job_id"])
    assert store.waiting_jobs(db) == []


@pytest.mark.parametrize("algorithm, expected", [("priority", 0), ("sjf", 1)])
def test_dispatch_uses_the_chosen_algorithm(db, algorithm, expected):
    messages = [message("video_compress", "high"), message("photo_resize", "low")]
    for new in messages:
        store.add_job(db, new)
    job = store.dispatch_next(db, algorithm, workers=1)
    assert job.job_id == messages[expected]["job_id"]


def test_nothing_waiting(db):
    assert store.dispatch_next(db, "adaptive", workers=1) is None
    assert store.unfinished_seconds(db) == 0


def test_unfinished_work_ignores_finished_jobs(db):
    done, running = message("video_compress"), message("invoice_ocr")
    store.add_job(db, done)
    store.add_job(db, running)
    db.execute("UPDATE jobs SET status = 'COMPLETED' WHERE job_id = %s", (done["job_id"],))
    db.execute("UPDATE jobs SET status = 'RUNNING' WHERE job_id = %s", (running["job_id"],))
    assert store.unfinished_seconds(db) == 8
