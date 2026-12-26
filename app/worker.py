"""Processes waiting imports.

PostgreSQL is the queue. A worker holds an advisory lock while it works; if it dies, the
database drops the lock and another worker starts that import again. Results are written in
one transaction, so an import is either complete or untouched.
"""

import logging
import os
import signal
import threading

from psycopg.types.json import Jsonb

from app.config import MAX_ATTEMPTS, UPLOAD_DIR
from app.db import connect, create_tables
from app.pipeline import run
from app.reading import BadFile

log = logging.getLogger("worker")
LOCK = "hashtextextended(%s::text, 72)"


def claim(c):
    waiting = c.execute(
        "SELECT id FROM imports WHERE status IN ('queued', 'processing') ORDER BY created_at LIMIT 20"
    ).fetchall()
    for w in waiting:
        if not c.execute(f"SELECT pg_try_advisory_lock({LOCK}) AS ok", (w["id"],)).fetchone()["ok"]:
            continue
        job = c.execute(
            """UPDATE imports SET status = 'processing', attempts = attempts + 1
               WHERE id = %s AND status IN ('queued', 'processing') RETURNING *""",
            (w["id"],),
        ).fetchone()
        if job:
            return job
        release(c, w["id"])
    return None


def release(c, import_id):
    c.execute(f"SELECT pg_advisory_unlock({LOCK})", (import_id,))


def save(c, import_id, out):
    with c.transaction():
        for table in ("source_rows", "merges", "reviews"):
            c.execute(f"DELETE FROM {table} WHERE import_id = %s", (import_id,))
        with c.cursor().copy(
            "COPY source_rows (import_id, row_no, line, raw, clean, issues, person) FROM STDIN"
        ) as copy:
            for n in range(len(out.raw)):
                copy.write_row(
                    (
                        import_id,
                        n,
                        out.lines[n],
                        Jsonb(out.raw[n]),
                        Jsonb(out.clean[n]),
                        Jsonb(out.issues[n]),
                        out.person[n],
                    )
                )
        with c.cursor() as cur:
            cur.executemany(
                """INSERT INTO merges (import_id, kept, absorbed, moved, row_a, row_b, score, reasons, source)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'automatic')""",
                [(import_id, m.kept, m.absorbed, m.moved, *m.pair, m.score, Jsonb(out.why(*m.pair)))
                 for m in out.result.merges],
            )  # fmt: skip
            cur.executemany(
                "INSERT INTO reviews (import_id, row_a, row_b, score, reasons) VALUES (%s, %s, %s, %s, %s)",
                [(import_id, i, j, s, Jsonb(out.why(i, j))) for i, j, s in out.result.reviews],
            )
        if os.environ.get("CRASH_BEFORE_COMMIT"):  # used only by the crash test
            os._exit(9)
        c.execute(
            "UPDATE imports SET status = 'ready', report = %s, error = NULL, finished_at = now() WHERE id = %s",
            (Jsonb(out.report), import_id),
        )


def fail(c, import_id, message):
    c.execute(
        "UPDATE imports SET status = 'failed', error = %s, finished_at = now() WHERE id = %s", (message, import_id)
    )


def work_once(c) -> bool:
    job = claim(c)
    if not job:
        return False
    try:
        if job["attempts"] > MAX_ATTEMPTS:
            fail(c, job["id"], "This file stopped the import several times, so it was set aside")
            return True
        path = UPLOAD_DIR / f"{job['id']}{'.xlsx' if job['filename'].lower().endswith('.xlsx') else '.csv'}"
        save(c, job["id"], run(path, job["mapping"]))
        log.info("import %s ready", job["id"])
    except BadFile as e:
        fail(c, job["id"], str(e))
    except Exception:
        log.exception("import %s failed", job["id"])
        fail(c, job["id"], "Something went wrong while processing this file")
    finally:
        if not c.closed:
            release(c, job["id"])
    return True


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    stop = threading.Event()
    for s in (signal.SIGTERM, signal.SIGINT):
        signal.signal(s, lambda *_: stop.set())
    create_tables()
    with connect(autocommit=True) as c:
        while not stop.is_set():
            if not work_once(c):
                stop.wait(1)


if __name__ == "__main__":
    main()
