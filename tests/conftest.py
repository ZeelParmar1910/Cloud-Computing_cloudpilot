from uuid import uuid4

import psycopg
import pytest
from botocore.exceptions import BotoCoreError

from shared.database import connect, create_tables
from shared.queues import Queue, connect_sqs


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


@pytest.fixture
def make_queue():
    """Creates queues with random names, so tests never touch your real ones."""
    sqs, created = connect_sqs(), []

    def make():
        name = f"test-{uuid4()}"
        try:
            sqs.create_queue(QueueName=name)
        except BotoCoreError:
            pytest.skip("queues are not running: docker compose up -d --wait")
        created.append(Queue(sqs, name))
        return created[-1]

    yield make
    for queue in created:
        sqs.delete_queue(QueueUrl=queue.url)
