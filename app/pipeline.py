"""One import from file to proposed result. Pure: reads a file, returns data, writes nothing."""

from dataclasses import dataclass
from pathlib import Path

from app.cleaning import clean_date, clean_email, clean_name, clean_phone, clean_pincode, clean_text, date_order
from app.config import MAX_ROWS
from app.matching import Result, explain, find_duplicates, record
from app.reading import BadFile, read_rows

CLEANERS = {
    "phone": clean_phone, "email": clean_email, "pincode": clean_pincode,
    "address": clean_text, "locality": clean_text,
}  # fmt: skip


@dataclass
class Outcome:
    lines: list[int]
    raw: list[dict]
    clean: list[dict]
    issues: list[list[dict]]
    person: list[int]
    result: Result
    records: list[dict]
    report: dict

    def why(self, i: int, j: int) -> list[str]:
        return explain(self.records[i], self.records[j])


def run(path: Path, mapping: dict[str, str]) -> Outcome:
    rows = read_rows(path)
    (_, headers), raw, lines = next(rows), [], []
    for line, r in rows:
        if len(raw) >= MAX_ROWS:
            raise BadFile(f"This file has more than {MAX_ROWS:,} rows")
        raw.append(r)
        lines.append(line)
    if not raw:
        raise BadFile("This file has a header but no rows")
    at = {field: headers.index(column) for field, column in mapping.items()}
    dates = [r[at["date_of_birth"]] for r in raw] if "date_of_birth" in at else []
    day_first, sure = date_order(dates)

    clean, issues = [], []
    for r in raw:
        values, bad = {}, []
        parts = [r[at[f]] for f in ("name", "first_name", "last_name") if f in at]
        checks = [("name", clean_name(" ".join(parts)))]
        checks += [(f, fn(r[at[f]])) for f, fn in CLEANERS.items() if f in at]
        if "date_of_birth" in at:
            checks.append(("date_of_birth", clean_date(r[at["date_of_birth"]], day_first)))
        for field, (value, problem) in checks:
            values[field] = value
            if problem:
                bad.append({"field": field, "message": problem})
        clean.append(values)
        issues.append(bad)

    def usable(v, bad, field):
        return "" if any(b["field"] == field for b in bad) else v.get(field, "")

    records = [
        record(v["name"], usable(v, b, "date_of_birth").replace("-", ""), usable(v, b, "phone"),
               v.get("address", ""), v.get("locality", ""), usable(v, b, "pincode"))
        for v, b in zip(clean, issues)
    ]  # fmt: skip
    result = find_duplicates(records)
    person = list(range(len(raw)))
    for m in result.merges:
        for x in m.moved:
            person[x] = m.kept

    cells = len(clean) * len(clean[0])
    filled = sum(bool(v) for r in clean for v in r.values())
    flagged = sum(map(len, issues))
    report = {
        "rows": len(raw), "people": len(set(person)), "merges": len(result.merges), "reviews": len(result.reviews),
        "issues": flagged,
        "quality": {"filled": round(filled / cells, 3), "valid": round(1 - flagged / cells, 3),
                    "unique": round(len(set(person)) / len(raw), 3)},
        "date_order": {"day_first": day_first, "certain": sure} if dates else None,
        "matching": result.stats,
    }  # fmt: skip
    return Outcome(lines, [dict(zip(headers, r)) for r in raw], clean, issues, person, result, records, report)
