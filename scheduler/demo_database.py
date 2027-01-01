"""Shows each algorithm choosing jobs from the real database.

Run from the project folder:  python -m scheduler.demo_database

Everything happens in a transaction that is undone at the end, so the demo
never changes your data.
"""

from uuid import uuid4

from scheduler.algorithms import ALGORITHMS
from scheduler.scaling import desired_workers
from scheduler.store import add_job, dispatch_next, unfinished_seconds
from shared.database import connect, create_tables

# name, job type, priority, seconds already waited
EXAMPLES = [
    ("old bulk video", "video_compress", "low", 240),
    ("standard photo", "photo_resize", "medium", 30),
    ("express invoice", "invoice_ocr", "high", 10),
    ("bulk photo", "photo_resize", "low", 5),
]


def main():
    with connect() as connection:
        create_tables(connection)
        for algorithm in ALGORITHMS:
            with connection.transaction(force_rollback=True):
                connection.execute("DELETE FROM jobs")
                names = {}
                for name, job_type, priority, waited in EXAMPLES:
                    job_id = str(uuid4())
                    names[job_id] = name
                    add_job(
                        connection,
                        {
                            "job_id": job_id,
                            "job_type": job_type,
                            "priority": priority,
                            "payload": {"input_key": f"uploads/{job_id}/example"},
                            "submitted_at": "2027-01-05T10:15:00Z",
                        },
                    )
                    connection.execute(
                        "UPDATE jobs SET queued_at = now() - make_interval(secs => %s)"
                        " WHERE job_id = %s",
                        (waited, job_id),
                    )
                work = unfinished_seconds(connection)
                order = []
                while job := dispatch_next(connection, algorithm, workers=1):
                    order.append(names[job.job_id])
            print(f"{algorithm:<9} {' -> '.join(order)}")
        print(f"\n{work:.0f} seconds of work -> {desired_workers(work)} worker(s)")


if __name__ == "__main__":
    main()
