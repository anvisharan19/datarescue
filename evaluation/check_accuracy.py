"""Accuracy of the shipped model on each labelled file. Writes evaluation/results.json."""

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from app.matching import find_duplicates
from evaluation.data_sets import DATA, contacts, febrl, merged_pairs, same_person_pairs, score

FILES = {
    "contacts_sealed": (contacts, "contacts_sealed.csv", "names, streets and areas never used in tuning"),
    "students_sealed": (contacts, "students_sealed.csv", "as above, everyone born within three years"),
    "contacts_dev": (contacts, "contacts_dev.csv", "used in tuning"),
    "students_dev": (contacts, "students_dev.csv", "used in tuning"),
    "febrl_2": (febrl, "dataset2.csv", "used in tuning"),
    "febrl_3": (febrl, "dataset3.csv", "used in tuning"),
}


def exact_match(rows):
    """Baseline: identical name plus identical birth date or phone, after the same cleaning."""
    pairs = set()
    for key in ("dob", "phone"):
        ids = [(*sorted(r["name"]), r[key]) if r["name"] and r[key] else i for i, r in enumerate(rows)]
        pairs |= same_person_pairs(ids)
    return pairs


def check(name):
    load, file, note = FILES[name]
    rows, labels = load(DATA / file)
    true, res = same_person_pairs(labels), find_duplicates(rows)
    merged = merged_pairs(res.merges, len(rows))
    review = {(i, j) for i, j, _ in res.reviews}
    return name, {
        "note": note,
        "rows": len(rows),
        "true_pairs": len(true),
        "exact_match": score(exact_match(rows), true),
        "automatic": score(merged, true),
        "review_pairs": len(review),
        "review_real": len(review & true),
    }


if __name__ == "__main__":
    present = [n for n, f in FILES.items() if (DATA / f[1]).exists()]
    with ProcessPoolExecutor(4) as ex:
        out = dict(ex.map(check, present))
    Path(__file__).with_name("results.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=1))
