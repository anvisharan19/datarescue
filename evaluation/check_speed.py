"""Checks that pruning changes nothing, then times larger lists."""

import json
import sys
import time

from app.matching import find_duplicates
from evaluation.data_sets import DATA, contacts, merged_pairs, same_person_pairs, score
from evaluation.make_contacts import make


def timed(rows, **kw):
    t = time.perf_counter()
    return find_duplicates(rows, **kw), time.perf_counter() - t


if __name__ == "__main__":
    if len(sys.argv) == 1:
        rows, labels = contacts(DATA / "contacts_dev.csv")
        full, slow = timed(rows, pruning=False)
        fast, quick = timed(rows)
        same = full.merges == fast.merges and full.reviews == fast.reviews
        print(f"dev: identical={same} {slow:.1f}s -> {quick:.1f}s {fast.stats}")
        print(
            "dev:", score(merged_pairs(fast.merges, len(rows)), same_person_pairs(labels)), "review", len(fast.reviews)
        )
    for n in map(int, sys.argv[1:]):
        path = DATA / f"contacts_speed_{n}.csv"
        make("dev", 5, n, pins_per_area=max(3, n // 800)).to_csv(path, index=False)
        rows, labels = contacts(path)
        res, secs = timed(rows)
        print(json.dumps({"rows": len(rows), "seconds": round(secs, 1), **res.stats, "review": len(res.reviews),
                          **score(merged_pairs(res.merges, len(rows)), same_person_pairs(labels))}))  # fmt: skip
