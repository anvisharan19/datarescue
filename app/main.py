import csv
import io
import uuid
from contextlib import asynccontextmanager
from itertools import islice
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, UploadFile
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool
from pydantic import BaseModel

from app import people
from app.config import DATABASE_URL, MAX_UPLOAD_BYTES, UPLOAD_DIR
from app.db import create_tables, dict_row
from app.mapping import problems, suggest
from app.reading import BadFile, read_rows

pool = ConnectionPool(DATABASE_URL, kwargs={"row_factory": dict_row}, min_size=1, max_size=8, open=False)


@asynccontextmanager
async def lifespan(_):
    create_tables()
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    pool.open()
    yield
    pool.close()


app = FastAPI(title="DataRescue", lifespan=lifespan)


@app.exception_handler(people.Conflict)
def conflict(_, e):
    return JSONResponse({"detail": str(e)}, 409)


def db():
    with pool.connection() as c:
        yield c


Db = Annotated[object, Depends(db, scope="function")]  # commit before the reply is sent
Limit = Annotated[int, Query(ge=1, le=500)]
Offset = Annotated[int, Query(ge=0)]


class Start(BaseModel):
    mapping: dict[str, str]


class Decision(BaseModel):
    decision: Literal["same", "different"]


def find(c, import_id, *statuses, change=False):
    row = people.lock(c, import_id) if change else None
    row = row or c.execute("SELECT * FROM imports WHERE id = %s", (import_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Import not found")
    if statuses and row["status"] not in statuses:
        raise HTTPException(409, f"This import is {row['status']}")
    return row


@app.get("/api/health")
def health(c: Db):
    c.execute("SELECT 1")
    return {"ok": True}


@app.post("/api/imports", status_code=201)
def upload(file: UploadFile, c: Db):
    name = (file.filename or "").replace("\\", "/").split("/")[-1][:200]
    suffix = "." + name.lower().rpartition(".")[2]
    if suffix not in (".csv", ".xlsx"):
        raise HTTPException(415, "Please upload a .csv or .xlsx file")
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"Files can be up to {MAX_UPLOAD_BYTES // 1024 // 1024} MB")
    import_id = uuid.uuid4()
    path = UPLOAD_DIR / f"{import_id}{suffix}"
    path.write_bytes(data)
    try:
        rows = read_rows(path)
        _, headers = next(rows)
        sample = [r for _, r in islice(rows, 200)]
        suggested = suggest(headers, sample)
        c.execute(
            """INSERT INTO imports (id, filename, status, headers, suggested, preview)
               VALUES (%s, %s, 'uploaded', %s, %s, %s)""",
            (import_id, name, Jsonb(headers), Jsonb(suggested), Jsonb(sample[:5])),
        )
    except BadFile as e:
        path.unlink(missing_ok=True)
        raise HTTPException(422, str(e)) from e
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return {"id": import_id, "headers": headers, "suggested_mapping": suggested, "preview": sample[:5]}


@app.get("/api/imports/{import_id}")
def show(import_id: uuid.UUID, c: Db):
    row = find(c, import_id)
    if row["status"] in ("ready", "approved"):
        row["counts"] = people.counts(c, import_id)
    return row


@app.post("/api/imports/{import_id}/start", status_code=202)
def start(import_id: uuid.UUID, body: Start, c: Db):
    row = find(c, import_id, "uploaded", "failed", change=True)
    if wrong := problems(body.mapping, row["headers"]):
        raise HTTPException(422, wrong)
    c.execute(
        "UPDATE imports SET status = 'queued', mapping = %s, attempts = 0, error = NULL WHERE id = %s",
        (Jsonb(body.mapping), import_id),
    )
    return {"id": import_id, "status": "queued"}


@app.get("/api/imports/{import_id}/rows")
def rows(import_id: uuid.UUID, c: Db, only_issues: bool = False, limit: Limit = 50, offset: Offset = 0):
    find(c, import_id)
    return c.execute(
        """SELECT line AS row, raw, clean, issues FROM source_rows
           WHERE import_id = %s AND (NOT %s OR issues <> '[]') ORDER BY row_no LIMIT %s OFFSET %s""",
        (import_id, only_issues, limit, offset),
    ).fetchall()


PAIR = """SELECT t.*, a.clean AS a, b.clean AS b, a.line AS line_a, b.line AS line_b FROM {} t
          JOIN source_rows a ON a.import_id = t.import_id AND a.row_no = t.row_a
          JOIN source_rows b ON b.import_id = t.import_id AND b.row_no = t.row_b
          WHERE t.import_id = %s {} ORDER BY {} LIMIT %s OFFSET %s"""


def pair(r):
    first = {"row": r["line_a"], **r["a"]}
    return {"id": r["id"], "score": round(r["score"], 3), "reasons": r["reasons"], "first": first,
            "second": {"row": r["line_b"], **r["b"]}}  # fmt: skip


@app.get("/api/imports/{import_id}/merges")
def merges(import_id: uuid.UUID, c: Db, limit: Limit = 50, offset: Offset = 0):
    find(c, import_id)
    found = c.execute(PAIR.format("merges", "", "t.score, t.id"), (import_id, limit, offset)).fetchall()
    return [{**pair(r), "source": r["source"], "undone": r["undone_at"] is not None} for r in found]


@app.get("/api/imports/{import_id}/reviews")
def reviews(import_id: uuid.UUID, c: Db, limit: Limit = 50, offset: Offset = 0):
    find(c, import_id)
    sql = PAIR.format("reviews", "AND t.decision IS NULL AND a.person <> b.person", "t.score DESC, t.id")
    return [pair(r) for r in c.execute(sql, (import_id, limit, offset)).fetchall()]


@app.post("/api/imports/{import_id}/reviews/{review_id}")
def decide(import_id: uuid.UUID, review_id: int, body: Decision, c: Db):
    find(c, import_id, "ready", "approved", change=True)
    if not (done := people.decide(c, import_id, review_id, body.decision)):
        raise HTTPException(404, "Review not found")
    return done


@app.delete("/api/imports/{import_id}/reviews/{review_id}")
def reopen(import_id: uuid.UUID, review_id: int, c: Db):
    """Takes back an answer, so the pair is waiting for a decision again."""
    find(c, import_id, "ready", "approved", change=True)
    if not (done := people.reopen(c, import_id, review_id)):
        raise HTTPException(404, "Review not found")
    return done


@app.post("/api/imports/{import_id}/merges/{merge_id}/undo")
def undo(import_id: uuid.UUID, merge_id: int, c: Db):
    find(c, import_id, "ready", "approved", change=True)
    if not (done := people.undo(c, import_id, merge_id)):
        raise HTTPException(404, "Merge not found")
    return done


@app.post("/api/imports/{import_id}/approve")
def approve(import_id: uuid.UUID, c: Db):
    find(c, import_id, "ready", change=True)
    c.execute("UPDATE imports SET status = 'approved' WHERE id = %s", (import_id,))
    return {"id": import_id, "status": "approved"}


@app.get("/api/imports/{import_id}/people")
def list_people(import_id: uuid.UUID, c: Db, limit: Limit = 50, offset: Offset = 0):
    find(c, import_id, "ready", "approved")
    return people.people(c, import_id)[offset : offset + limit]


def safe(text: str) -> str:
    """Stops a cell such as =HYPERLINK(...) from running when the export is opened in Excel."""
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


@app.get("/api/imports/{import_id}/export.csv")
def export(import_id: uuid.UUID, c: Db):
    find(c, import_id, "approved")
    found, out = people.people(c, import_id), io.StringIO()
    w = csv.writer(out)
    w.writerow(found[0])
    for p in found:
        w.writerow([safe(v) if isinstance(v, str) else " ".join(map(str, v)) for v in p.values()])
    return Response(
        "\ufeff" + out.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="cleaned-{import_id}.csv"'},
    )


site = Path(__file__).parent.parent / "web" / "dist"
if site.exists():
    app.mount("/", StaticFiles(directory=site, html=True))
