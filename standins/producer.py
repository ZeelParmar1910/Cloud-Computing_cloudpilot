"""Pretends to be the API: puts 6 jobs into the intake queue.

Run from the project folder:  python -m standins.producer
Siddhu's real API replaces this.
"""

from datetime import datetime, timezone
from uuid import uuid4

from shared.queues import Queue, connect_sqs

JOBS = [
    ("video_compress", "low"),
    ("video_compress", "medium"),
    ("photo_resize", "low"),
    ("invoice_ocr", "medium"),
    ("photo_resize", "medium"),
    ("invoice_ocr", "high"),
]


def make_message(job_type, priority):
    job_id = str(uuid4())
    return {
        "schema_version": 1,
        "job_id": job_id,
        "job_type": job_type,
        "priority": priority,
        "payload": {"input_key": f"uploads/{job_id}/example"},
        "submitted_at": datetime.now(timezone.utc).isoformat(),
    }


def main():
    intake = Queue(connect_sqs(), "intake")
    for job_type, priority in JOBS:
        message = make_message(job_type, priority)
        intake.send(message)
        print(f"sent {message['job_id'][:8]}  {priority:<6} {job_type}")


if __name__ == "__main__":
    main()
