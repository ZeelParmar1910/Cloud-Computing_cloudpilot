"""Opens the database and creates the jobs table if it is missing."""

import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

DEFAULT_URL = "postgresql://cloudpilot:local-only@127.0.0.1:5433/cloudpilot"


def connect():
    # autocommit: every statement is saved at once, unless we open a transaction.
    return psycopg.connect(
        os.environ.get("DATABASE_URL", DEFAULT_URL),
        autocommit=True,
        row_factory=dict_row,
        connect_timeout=3,
    )


def create_tables(connection):
    schema = Path(__file__).with_name("schema.sql")
    connection.execute(schema.read_text(encoding="utf-8"))
