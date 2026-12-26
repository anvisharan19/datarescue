"""Loads the labelled test files into the shape the matcher uses."""

from collections import defaultdict
from itertools import combinations
from pathlib import Path

import pandas as pd

from app.cleaning import clean_date, clean_phone, date_order
from app.matching import record, words

DATA = Path(__file__).parent / "data"


def contacts(path):
    d = pd.read_csv(path, dtype=str, keep_default_na=False)
    d["dob"] = ""
    for _, g in d.groupby("source"):
        order, _ = date_order(g.date_of_birth.tolist())
        d.loc[g.index, "dob"] = [clean_date(v, order)[0].replace("-", "") for v in g.date_of_birth]
    rows = [
        record(r.name, r.dob, clean_phone(r.phone)[0], r.address, r.locality, r.pincode)
        for r in d.itertuples(index=False)
    ]
    return rows, d.entity.astype(int).tolist()


def febrl(path):
    d = pd.read_csv(path, dtype=str, skipinitialspace=True, keep_default_na=False)
    d.columns = d.columns.str.strip()
    tidy = lambda s: words(s.replace("-", "").replace("'", ""))  # noqa: E731
    rows = [
        record(f"{tidy(r.given_name)} {tidy(r.surname)}", r.date_of_birth.strip(), "",
               f"{r.street_number} {tidy(r.address_1)}", r.suburb, r.postcode)
        for r in d.itertuples()
    ]  # fmt: skip
    return rows, d.rec_id.str.extract(r"rec-(\d+)-")[0].astype(int).tolist()


def same_person_pairs(labels):
    by = defaultdict(list)
    for i, e in enumerate(labels):
        by[e].append(i)
    return {p for v in by.values() for p in combinations(v, 2)}


def merged_pairs(merges, n):
    person = list(range(n))
    for m in merges:
        for r in m.moved:
            person[r] = m.kept
    return same_person_pairs(person)


def score(found, true):
    good = len(found & true)
    return {"found": len(found), "wrong": len(found) - good,
            "precision": round(good / max(len(found), 1), 4), "recall": round(good / max(len(true), 1), 4)}  # fmt: skip
