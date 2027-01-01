
"""CloudPilot worker entry point."""

import os
import socket

from shared.queues import Queue, connect_sqs


VISIBILITY_TIMEOUT = 60


def create_worker_id():
    """Give each worker a unique identifier."""
    return f"{socket.gethostname()}-{os.getpid()}"


def extend_visibility(dispatch, message):
    """Keep a received SQS message hidden for another 60 seconds."""
    dispatch.sqs.change_message_visibility(
        QueueUrl=dispatch.url,
        ReceiptHandle=message.receipt,
        VisibilityTimeout=VISIBILITY_TIMEOUT,
    )


def main():
    worker_id = create_worker_id()
    dispatch = Queue(connect_sqs(), "dispatch")

    print(f"Worker {worker_id} started.", flush=True)
    print("Waiting for jobs...", flush=True)


if __name__ == "__main__":
    main()
