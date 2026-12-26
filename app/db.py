from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from app.config import DATABASE_URL


def connect(**kw) -> psycopg.Connection:
    return psycopg.connect(DATABASE_URL, row_factory=dict_row, **kw)


def create_tables() -> None:
    with connect() as c:
        c.execute("SELECT pg_advisory_xact_lock(7201)")  # two containers may start together
        c.execute(Path(__file__).with_name("schema.sql").read_text())
