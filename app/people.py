"""Merging and undoing on saved imports, and the final list of people."""

from collections import Counter

from psycopg.types.json import Jsonb


class Conflict(Exception):
    """The request clashes with an earlier decision; the message is safe to show."""


def lock(c, import_id):
    """Changes to one import happen one at a time."""
    return c.execute("SELECT * FROM imports WHERE id = %s FOR UPDATE", (import_id,)).fetchone()


def _person(c, import_id, row_no):
    r = c.execute("SELECT person FROM source_rows WHERE import_id = %s AND row_no = %s", (import_id, row_no)).fetchone()
    return r["person"]


def decide(c, import_id, review_id, decision):
    review = c.execute("SELECT * FROM reviews WHERE id = %s AND import_id = %s", (review_id, import_id)).fetchone()
    if not review:
        return None
    if review["decision"]:
        raise Conflict("This pair was already decided")
    if decision == "same":
        join(c, import_id, review)
    c.execute("UPDATE reviews SET decision = %s, decided_at = now() WHERE id = %s", (decision, review_id))
    return {"id": review_id, "decision": decision}


def join(c, import_id, review):
    a, b = sorted((_person(c, import_id, review["row_a"]), _person(c, import_id, review["row_b"])))
    if a == b:
        return
    clash = c.execute(
        """SELECT v.row_a, v.row_b FROM reviews v
           JOIN source_rows x ON x.import_id = v.import_id AND x.row_no = v.row_a
           JOIN source_rows y ON y.import_id = v.import_id AND y.row_no = v.row_b
           WHERE v.import_id = %s AND v.decision = 'different'
             AND ((x.person = %s AND y.person = %s) OR (x.person = %s AND y.person = %s)) LIMIT 1""",
        (import_id, a, b, b, a),
    ).fetchone()
    if clash:
        raise Conflict(f"Rows {clash['row_a'] + 1} and {clash['row_b'] + 1} were marked as different people")
    moved = c.execute(
        "UPDATE source_rows SET person = %s WHERE import_id = %s AND person = %s RETURNING row_no", (a, import_id, b)
    ).fetchall()
    c.execute(
        """INSERT INTO merges (import_id, kept, absorbed, moved, row_a, row_b, score, reasons, source)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'person')""",
        (import_id, a, b, sorted(r["row_no"] for r in moved), review["row_a"], review["row_b"], review["score"],
         Jsonb(review["reasons"])),
    )  # fmt: skip


def undo(c, import_id, merge_id):
    m = c.execute("SELECT * FROM merges WHERE id = %s AND import_id = %s", (merge_id, import_id)).fetchone()
    if not m:
        return None
    if m["undone_at"]:
        raise Conflict("This merge was already undone")
    # The kept person may since have been absorbed by another merge, so look up where the rows are now.
    # Rows already split off by a different undo stay where they are.
    now = _person(c, import_id, m["absorbed"])
    back = c.execute(
        """UPDATE source_rows SET person = %s
           WHERE import_id = %s AND person = %s AND row_no = ANY(%s) RETURNING row_no""",
        (m["absorbed"], import_id, now, m["moved"]),
    ).fetchall()
    c.execute("UPDATE merges SET undone_at = now() WHERE id = %s", (merge_id,))
    c.execute(
        """INSERT INTO reviews (import_id, row_a, row_b, score, reasons, decision, decided_at)
           VALUES (%s, %s, %s, %s, %s, 'different', now())
           ON CONFLICT (import_id, row_a, row_b) DO UPDATE SET decision = 'different', decided_at = now()""",
        (import_id, m["row_a"], m["row_b"], m["score"], Jsonb(m["reasons"])),
    )
    return {"id": merge_id, "rows_restored": sorted(r["row_no"] + 1 for r in back)}


def best_values(rows: list[dict]) -> dict:
    """One record from several: valid values first, then the most common, then the longest, then the first seen."""
    out = {}
    for field in rows[0]["clean"]:
        good, flagged = [], []
        for r in rows:
            if r["clean"][field]:
                bad = any(i["field"] == field for i in r["issues"])
                (flagged if bad else good).append(r["clean"][field])
        values = good or flagged
        if field == "name":  # a full name beats "A. Sharan", however often the short form appears
            full = [v for v in values if all(len(w.strip(".")) > 1 for w in v.split()) and " " in v]
            values = full or values
        count = Counter(values)
        out[field] = max(values, key=lambda v: (count[v], len(v))) if values else ""
    return out


def people(c, import_id):
    rows = c.execute(
        "SELECT row_no, person, clean, issues FROM source_rows WHERE import_id = %s ORDER BY person, row_no",
        (import_id,),
    ).fetchall()
    by: dict[int, list] = {}
    for r in rows:
        by.setdefault(r["person"], []).append(r)
    return [{**best_values(g), "source_rows": [r["row_no"] + 1 for r in g]} for g in by.values()]
