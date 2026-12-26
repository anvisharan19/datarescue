"""The whole journey against a real PostgreSQL."""

import csv
import io
import os
import subprocess
import sys

import pytest
from openpyxl import Workbook

from app.db import connect
from app.worker import claim, work_once

CSV = """Full Name,Mobile,DOB,Address,Area,Pin Code
Ahana Sharan,+91 98765 43210,25/03/2001,12 MG Road,Adyar,600020
A. Sharan,09876543210,25/03/2001,"No. 12, MG Rd",Adyar,600020
SHARAN AHANA,9876543210,,12 MG Road,Adyar,600020
Ravi Iyer,9000000001,01/02/1999,4 Temple Street,Velachery,600042
=Meena Nair,12345,31/02/2000,9 Park Lane,Adyar,600020
"""


def begin(api, conn, text=CSV, name="club.csv", work=True):
    r = api.post("/api/imports", files={"file": (name, text)})
    assert r.status_code == 201, r.text
    body = r.json()
    mapping = {f: v["column"] for f, v in body["suggested_mapping"].items()}
    assert api.post(f"/api/imports/{body['id']}/start", json={"mapping": mapping}).status_code == 202
    if work:
        assert work_once(conn)
    return f"/api/imports/{body['id']}"


def groups(api, url):
    """Rows by person, counting the first person as 1 (Excel calls that row 2)."""
    return sorted([n - 1 for n in p["source_rows"]] for p in api.get(f"{url}/people").json())


def test_upload_clean_merge_approve_export(api, conn):
    url = begin(api, conn)
    done = api.get(url).json()
    assert done["status"] == "ready", done
    assert done["report"]["rows"] == 5 and done["report"]["people"] == 3
    assert groups(api, url) == [[1, 2, 3], [4], [5]]
    assert api.get(f"{url}/export.csv").status_code == 409  # nothing leaves before approval
    assert api.post(f"{url}/approve").status_code == 200
    out = list(csv.DictReader(io.StringIO(api.get(f"{url}/export.csv").text.lstrip("\ufeff"))))
    assert out[0]["name"] == "Ahana Sharan" and out[0]["phone"] == "9876543210"
    assert out[0]["date_of_birth"] == "2001-03-25" and out[0]["source_rows"] == "2 3 4"
    assert out[2]["name"].startswith("'=")


def test_each_bad_cell_is_explained_and_the_original_is_kept(api, conn):
    url = begin(api, conn)
    (row,) = api.get(f"{url}/rows", params={"only_issues": True}).json()
    assert row["row"] == 6 and row["raw"]["Mobile"] == "12345"
    assert {i["field"] for i in row["issues"]} == {"phone", "date_of_birth"}


def test_row_numbers_match_excel_even_after_blank_rows(api, conn):
    url = begin(api, conn, "Name,Phone\nAsha Rao,9876543210\n,\n\nRavi Iyer,12\n")
    (row,) = api.get(f"{url}/rows", params={"only_issues": True}).json()
    assert row["row"] == 5 and row["raw"]["Name"] == "Ravi Iyer"


def test_a_merged_person_gets_one_whole_address(api, conn):
    url = begin(
        api,
        conn,
        """Name,Phone,DOB,Address,Area,Pin Code
Joseph Thomas,9600011122,22/06/2003,5 Church Road,Tambaram,600045
Joseph Thomas,9600011122,22/06/2003,40 College Road,Adyar,600020
""",
    )
    (person,) = api.get(f"{url}/people").json()
    assert (person["address"], person["locality"], person["pincode"]) == ("5 Church Road", "Tambaram", "600045")


def test_undo_any_merge_in_any_order(api, conn):
    for order in ([0, 1], [1, 0]):
        url = begin(api, conn)
        merges = sorted(api.get(f"{url}/merges").json(), key=lambda m: m["id"])
        assert len(merges) == 2 and merges[0]["reasons"]
        for n in order:
            assert api.post(f"{url}/merges/{merges[n]['id']}/undo").status_code == 200
            assert sorted(sum(groups(api, url), [])) == [1, 2, 3, 4, 5]
        assert groups(api, url) == [[1], [2], [3], [4], [5]]
        assert api.post(f"{url}/merges/{merges[0]['id']}/undo").status_code == 409


def add_review(conn, url, a, b):
    return conn.execute(
        "INSERT INTO reviews (import_id, row_a, row_b, score, reasons) VALUES (%s, %s, %s, 0.5, '[]') RETURNING id",
        (url.split("/")[-1], a, b),
    ).fetchone()["id"]


def test_a_person_can_merge_undo_and_is_held_to_earlier_answers(api, conn):
    url = begin(api, conn)
    say = lambda i, d: api.post(f"{url}/reviews/{i}", json={"decision": d})  # noqa: E731
    first, second, third = (add_review(conn, url, a, b) for a, b in ((0, 3), (3, 4), (1, 4)))
    assert len(api.get(f"{url}/reviews").json()) == 3
    assert say(first, "same").status_code == 200
    assert groups(api, url) == [[1, 2, 3, 4], [5]]
    assert say(first, "same").status_code == 409
    assert say(second, "different").status_code == 200
    refused = say(third, "same")
    assert refused.status_code == 409 and "different people" in refused.json()["detail"]
    mine = next(m for m in api.get(f"{url}/merges").json() if m["source"] == "person")
    api.post(f"{url}/merges/{mine['id']}/undo")
    assert groups(api, url) == [[1, 2, 3], [4], [5]]


def test_an_answer_can_be_taken_back(api, conn):
    url = begin(api, conn)
    review = add_review(conn, url, 0, 3)
    count = lambda: api.get(url).json()["counts"]  # noqa: E731
    before = count()
    assert before == {"rows": 5, "people": 3, "rows_with_issues": 1, "merges": 2, "reviews": 1}
    for answer in ("same", "different"):
        api.post(f"{url}/reviews/{review}", json={"decision": answer})
        assert count()["reviews"] == 0
        assert api.delete(f"{url}/reviews/{review}").status_code == 200
        assert count() == before and groups(api, url) == [[1, 2, 3], [4], [5]]
    assert api.delete(f"{url}/reviews/{review}").status_code == 409


def test_excel_gives_the_same_result(api, conn):
    book, data = Workbook(), io.BytesIO()
    for r in csv.reader(io.StringIO(CSV.replace("=Meena", "Meena"))):
        book.active.append(r)
    book.save(data)
    url = begin(api, conn, data.getvalue(), "club.xlsx")
    assert groups(api, url) == [[1, 2, 3], [4], [5]]


def test_a_worker_killed_before_saving_leaves_nothing_behind_and_another_finishes(api, conn):
    url = begin(api, conn, work=False)
    env = {**os.environ, "CRASH_BEFORE_COMMIT": "1"}
    code = "from app.db import connect; from app.worker import work_once; work_once(connect(autocommit=True))"
    assert subprocess.run([sys.executable, "-c", code], env=env, timeout=60).returncode == 9
    assert conn.execute("SELECT count(*) AS n FROM source_rows").fetchone()["n"] == 0
    assert api.get(url).json()["status"] == "processing"
    assert work_once(conn)
    assert api.get(url).json()["status"] == "ready"
    assert groups(api, url) == [[1, 2, 3], [4], [5]]


def test_two_workers_never_take_the_same_import(api, conn):
    begin(api, conn, work=False)
    with connect(autocommit=True) as other:
        assert claim(conn) and claim(other) is None
        conn.execute("SELECT pg_advisory_unlock_all()")


def test_a_file_that_keeps_crashing_is_set_aside(api, conn):
    url = begin(api, conn, work=False)
    conn.execute("UPDATE imports SET attempts = 3")
    work_once(conn)
    assert api.get(url).json()["status"] == "failed"


@pytest.mark.parametrize(
    "name, data, status",
    [("a.pdf", b"x", 415), ("a.csv", b"", 422), ("a.xlsx", b"nope", 422), ("a.csv", b"x" * (21 << 20), 413)],
)
def test_bad_uploads_are_refused(api, conn, name, data, status):
    assert api.post("/api/imports", files={"file": (name, data)}).status_code == status


def test_unknown_import_and_bad_mapping(api, conn):
    assert api.get("/api/imports/00000000-0000-0000-0000-000000000000").status_code == 404
    made = api.post("/api/imports", files={"file": ("a.csv", "Name\nAsha\n")}).json()
    assert api.post(f"/api/imports/{made['id']}/start", json={"mapping": {"name": "X"}}).status_code == 422
