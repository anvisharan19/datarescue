"""Fits app/model.json on development data only. Never opens contacts_sealed.csv."""

import json
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold

from app.matching import FEATURES, Model, candidate_pairs, compare, group, has_support
from evaluation.data_sets import DATA, contacts, febrl, merged_pairs, same_person_pairs, score

SETS = {
    "febrl2": (febrl, "dataset2.csv"),
    "febrl3": (febrl, "dataset3.csv"),
    "contacts_dev": (contacts, "contacts_dev.csv"),
    "students_dev": (contacts, "students_dev.csv"),
}
GRID = [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.93, 0.95, 0.97, 0.98, 0.99, 0.995]


def build(n):
    f, p = SETS[n]
    R, E = f(DATA / p)
    T = same_person_pairs(E)
    L, Q, _ = candidate_pairs(R)
    P = list(zip(L.tolist(), Q.tolist()))
    X = np.array([compare(R[i], R[j]) for i, j in P])
    y = np.array([q in T for q in P])
    # Same share of duplicates in every file, so "has no phone column" can't stand in for "has many duplicates".
    w = np.where(y, 0.05 / y.sum(), 0.95 / (~y).sum()) * 20000
    return n, dict(R=R, T=T, P=P, L=L, Q=Q, ok=has_support(X), X=X, y=y, w=w, g=np.array([f"{n}{E[i]}" for i, _ in P]))


def sweep(job):
    n, s, coef, b = job

    def found(a, v):
        return merged_pairs(group(s["R"], s["L"], s["Q"], s["pr"], s["ok"], Model(coef, b, a, a, v)), len(s["R"]))

    return n, {(v, a): score(found(a, v), s["T"]) for v in (0.001, 0.01, 0.05) for a in GRID}


if __name__ == "__main__":
    t = time.time()
    with ProcessPoolExecutor(4) as ex:
        S = dict(ex.map(build, SETS))
        X, y, w, g = (np.concatenate([s[k] for s in S.values()]) for k in ("X", "y", "w", "g"))

        def fit(i):
            return LogisticRegression(C=1.0, max_iter=5000).fit(X[i], y[i], sample_weight=w[i])

        pr = np.zeros(len(y))
        for a, b in GroupKFold(5).split(X, y, g):
            pr[b] = fit(a).predict_proba(X[b])[:, 1]
        m = fit(np.arange(len(y)))
        at = 0
        for s in S.values():
            s["pr"] = pr[at : at + len(s["y"])]
            at += len(s["y"])
        res = dict(ex.map(sweep, [(n, s, m.coef_[0], m.intercept_[0]) for n, s in S.items()]))
    ok = [k for k in res["febrl2"] if min(r[k]["precision"] for r in res.values()) >= 0.995]
    veto, auto = max(ok, key=lambda k: sum(r[k]["recall"] for r in res.values()))
    dev = S["contacts_dev"]  # review cut-off: where a pair is still at least ~1-in-5 likely to be real
    low = auto
    for lo, hi in reversed(
        list(zip(GRID2 := [0.01, 0.02, 0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9], GRID2[1:] + [1.0]))
    ):
        z = (dev["pr"] >= lo) & (dev["pr"] < hi)
        if lo >= auto:
            continue
        if z.sum() and dev["y"][z].mean() < 0.2:
            break
        low = lo
    for n, s in S.items():
        z = (s["pr"] >= low) & (s["pr"] < auto)
        print(
            n,
            "true",
            len(s["T"]),
            "coverage",
            round(s["y"].sum() / len(s["T"]), 4),
            "|",
            res[n][veto, auto],
            "| review",
            int(z.sum()),
            "real",
            int(s["y"][z].sum()),
        )
    print("auto", auto, "veto", veto, "review", low, f"{time.time() - t:.0f}s")
    print(dict(zip(FEATURES, m.coef_[0].round(2))))
    json.dump(
        dict(
            coef=dict(zip(FEATURES, m.coef_[0].tolist())),
            intercept=float(m.intercept_[0]),
            auto=auto,
            veto=veto,
            review=low,
        ),
        open(Path(__file__).parent.parent / "app" / "model.json", "w"),
        indent=1,
    )
