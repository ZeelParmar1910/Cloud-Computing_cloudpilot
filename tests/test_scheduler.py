import pytest

from scheduler.main import free_places, send_jobs, take_new_jobs
from scheduler.store import count_jobs
from standins.producer import make_message
from standins.worker import work_once


def test_jobs_move_from_intake_to_database(db, make_queue):
    intake = make_queue()
    for _ in range(12):  # more than one batch of 10
        intake.send(make_message("photo_resize", "low"))
    assert take_new_jobs(intake, db) == 12
    assert count_jobs(db, "QUEUED") == 12
    assert intake.receive() == []


def test_same_message_twice_is_one_job(db, make_queue):
    intake, message = make_queue(), make_message("photo_resize", "low")
    intake.send(message)
    intake.send(message)
    assert take_new_jobs(intake, db) == 1


@pytest.mark.parametrize(
    "broken",
    [
        "just text",
        {"job_id": "missing everything else"},
        make_message("photo_resize", "low") | {"job_id": "not a uuid"},
        make_message("photo_resize", "low") | {"priority": "super urgent"},
    ],
)
def test_broken_message_does_not_stop_the_scheduler(db, make_queue, broken):
    intake = make_queue()
    intake.send(broken)
    intake.send(make_message("photo_resize", "low"))
    # Each statement needs its own savepoint here, because the test runs inside
    # one big transaction that is undone at the end.
    assert take_new_jobs(intake, SavepointConnection(db)) == 1


class SavepointConnection:
    def __init__(self, connection):
        self.connection = connection

    def execute(self, *args):
        with self.connection.transaction():
            return self.connection.execute(*args)


def test_dispatches_only_idle_workers_plus_one(db, make_queue):
    intake, dispatch = make_queue(), make_queue()
    for _ in range(10):
        intake.send(make_message("photo_resize", "low"))
    take_new_jobs(intake, db)
    assert len(send_jobs(dispatch, db, "fcfs", workers=3)) == 4
    assert free_places(db, workers=3) == 0
    assert send_jobs(dispatch, db, "fcfs", workers=3) == []


def test_every_job_is_finished_in_the_right_order(db, make_queue):
    intake, dispatch = make_queue(), make_queue()
    messages = [
        make_message("video_compress", "medium"),
        make_message("invoice_ocr", "medium"),
        make_message("photo_resize", "medium"),
    ]
    for message in messages:
        intake.send(message)
    take_new_jobs(intake, db)

    order = []
    while jobs := send_jobs(dispatch, db, "sjf", workers=1):
        order += [job.job_id for job in jobs]
        for _ in jobs:
            work_once(dispatch, db, wait=0, seconds=0)
    assert order == [message["job_id"] for message in reversed(messages)]
    assert count_jobs(db, "COMPLETED") == 3
