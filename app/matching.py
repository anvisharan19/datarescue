"""Decides which rows are the same person.

1. blocking  - only compare rows that share something (a phone, a birth date, ...)
2. pruning   - drop pairs that could not reach the review cut-off even if every
               remaining field matched perfectly, so no usable pair is lost
3. scoring   - weigh the evidence for and against
4. grouping  - join strongest pairs first, if a phone or address backs them up; two groups never join if any two
               members clearly look like different people
"""

import json
import math
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app.similarity import edits, jaro_winkler

FEATURES = [
    "name_best", "name_worst", "name_initial", "name_single",
    "dob_same", "dob_near", "dob_conflict", "phone_same", "phone_near", "phone_conflict",
    "address", "address_conflict", "house_same", "house_conflict", "pin_same", "pin_conflict", "locality",
]  # fmt: skip
STREET_WORDS = set(
    "street st road rd place pl crescent cres cross crs lane ln nagar ngr avenue ave "
    "close court ct circuit drive dr way no".split()
)
MAX_BLOCK = 300  # a value shared by more rows than this (e.g. 01/01/1990) says nothing useful


@dataclass
class Model:
    weights: np.ndarray
    intercept: float
    auto: float  # merge without asking
    review: float  # ask a person
    veto: float  # a pair this unlikely blocks two groups from joining

    @classmethod
    def load(cls, path: Path | None = None):
        m = json.loads((path or Path(__file__).with_name("model.json")).read_text())
        weights = np.array([m["coef"][f] for f in FEATURES])
        return cls(weights, m["intercept"], m["auto"], m["review"], m["veto"])

    def score(self, features) -> np.ndarray:
        x = np.asarray(features, dtype=float).reshape(-1, len(FEATURES))
        return 1 / (1 + np.exp(-(x @ self.weights + self.intercept)))


@dataclass
class Merge:
    kept: int
    absorbed: int
    moved: list[int]
    pair: tuple[int, int]
    score: float


@dataclass
class Result:
    merges: list[Merge]
    reviews: list[tuple[int, int, float]]
    stats: dict


def words(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def record(name="", dob="", phone="", address="", locality="", pin="") -> dict:
    """The shape the matcher compares. Dates are YYYYMMDD and phones are digits only."""
    parts = words(address).split()
    house = next((p for p in parts if p.isdigit()), "")
    street = "".join(p for p in parts if p not in STREET_WORDS and p != house)
    return {
        "name": words(name).split(), "dob": dob, "phone": phone, "address": street, "house": house,
        "locality": words(locality).replace(" ", ""), "pin": words(pin),
    }  # fmt: skip


def stretch(x: float, floor: float = 0.75) -> float:
    """Unrelated words still score 0.5-0.7 on Jaro-Winkler, so below the floor earns nothing."""
    return max(0.0, (x - floor) / (1 - floor))


def compare_words(a: str, b: str) -> tuple[float, bool]:
    if len(a) == 1 or len(b) == 1:
        return (0.8 if a[0] == b[0] else 0.0), True
    return stretch(jaro_winkler(a, b)), False


def swap_day_month(d: str) -> str:
    return d[:4] + d[6:] + d[4:6]


def compare_names(a: list[str], b: list[str]) -> tuple[float, float, float, float]:
    """(best word match, worst word match, used an initial?, only one word?), in any word order."""
    short, long = sorted((a, b), key=len)
    if not short:
        return 0.0, 0.0, 0.0, 1.0
    options = sorted(
        ((*compare_words(x, y), i, j) for i, x in enumerate(short) for j, y in enumerate(long)),
        key=lambda t: -t[0],
    )
    used_i, used_j, got = set(), set(), []
    for value, initial, i, j in options:
        if i not in used_i and j not in used_j:
            used_i.add(i)
            used_j.add(j)
            got.append((value, initial))
    return got[0][0], got[-1][0], float(any(initial for _, initial in got)), float(len(short) < 2)


def compare_text(a: str, b: str) -> float:
    return stretch(jaro_winkler(a, b))


def is_near(key: str, a: str, b: str) -> bool:
    return edits(a, b) == 1 or (key == "dob" and len(a) == 8 and a == swap_day_month(b))


def compare(a: dict, b: dict) -> list[float]:
    """Evidence for one pair. `score_pairs` does the same for millions; a test keeps them equal."""
    f = dict.fromkeys(FEATURES, 0.0)
    f["name_best"], f["name_worst"], f["name_initial"], f["name_single"] = compare_names(a["name"], b["name"])
    for k in ("dob", "phone"):
        if a[k] and b[k]:
            same = a[k] == b[k]
            f[k + ("_same" if same else "_near" if is_near(k, a[k], b[k]) else "_conflict")] = 1.0
    if a["address"] and b["address"]:
        f["address"] = compare_text(a["address"], b["address"])
        f["address_conflict"] = float(f["address"] < 0.3)
    for k in ("house", "pin"):
        if a[k] and b[k]:
            f[k + ("_same" if a[k] == b[k] else "_conflict")] = 1.0
    f["locality"] = compare_text(a["locality"], b["locality"])
    return [f[k] for k in FEATURES]


def explain(a: dict, b: dict) -> list[str]:
    """Plain-language reasons, in the same terms the score uses."""
    f = dict(zip(FEATURES, compare(a, b)))
    out = []
    if a["name"] and b["name"]:
        if f["name_worst"] < 0.3:
            out.append("Part of the name is different")
        elif f["name_initial"]:
            out.append("Name matches using an initial")
        else:
            out.append("Same name" if f["name_worst"] == 1 else "Similar name")
    for key, label in (("phone", "phone number"), ("dob", "birth date")):
        if f[key + "_same"]:
            out.append(f"Same {label}")
        elif f[key + "_near"]:
            out.append(f"Almost the same {label}")
        elif f[key + "_conflict"]:
            out.append(f"Different {label}")
    if a["address"] and b["address"]:
        same = f["address"] > 0.8 and not f["house_conflict"]
        out.append("Same address" if same else "Different address")
    if f["pin_same"]:
        out.append("Same PIN code")
    elif f["pin_conflict"]:
        out.append("Different PIN code")
    return out


def candidate_pairs(rows: list[dict], max_block: int = MAX_BLOCK) -> tuple[np.ndarray, np.ndarray, int]:
    blocks = defaultdict(list)
    for i, r in enumerate(rows):
        starts = sorted({w[:3] for w in r["name"] if len(w) > 1})
        keys = set()
        if r["dob"]:
            keys.add(("dob", r["dob"]))
        if r["phone"]:
            keys.add(("phone", r["phone"]))
        if r["address"]:
            keys.add(("address", r["address"], r["house"], r["locality"]))
        if len(starts) > 1:
            keys.add(("name", *starts))
        for s in starts:
            if r["pin"]:
                keys.add(("pin", r["pin"], s))
            if r["locality"]:
                keys.add(("locality", r["locality"], s))
        for k in keys:
            blocks[k].append(i)
    n, codes, skipped = len(rows), [], 0
    for ids in blocks.values():
        if len(ids) > max_block:
            skipped += 1
        elif len(ids) > 1:
            ids = np.array(ids, dtype=np.int64)
            a, b = np.triu_indices(len(ids), 1)
            codes.append(ids[a] * n + ids[b])
    if not codes:
        return np.empty(0, np.int64), np.empty(0, np.int64), skipped
    code = np.unique(np.concatenate(codes))
    return code // n, code % n, skipped


def _column(rows, key):
    values = np.array([r[key] for r in rows])
    return np.unique(values, return_inverse=True)[1], values != ""


def _digits(rows, key, size):
    out, ok = np.zeros((len(rows), size), np.uint8), np.zeros(len(rows), bool)
    for i, r in enumerate(rows):
        if len(r[key]) == size:
            out[i], ok[i] = np.frombuffer(r[key].encode("ascii", "replace"), np.uint8), True
    return out, ok


def _near(a, b, dates):
    diff = a != b
    count, first = diff.sum(1), diff.argmax(1)
    at, second = np.arange(len(a)), np.minimum(first + 1, a.shape[1] - 1)
    neighbours = (count == 2) & (a[at, first] == b[at, second]) & (a[at, second] == b[at, first])
    near = (count == 1) | neighbours
    if dates:
        near |= (a[:, [0, 1, 2, 3, 6, 7, 4, 5]] == b).all(1)
    return near


def prune(rows, left, right, model, chunk=1_000_000):
    """Keep pairs whose best possible score reaches the review cut-off."""
    w = dict(zip(FEATURES, model.weights))
    known = {k + s for k in ("dob", "phone") for s in ("_same", "_near", "_conflict")}
    known |= {k + s for k in ("house", "pin") for s in ("_same", "_conflict")}
    best_rest = model.intercept + sum(max(v, 0) for k, v in w.items() if k not in known)
    need = math.log(model.review / (1 - model.review)) - 1e-9
    codes = {k: _column(rows, k) for k in ("dob", "phone", "house", "pin")}
    digits = {"dob": _digits(rows, "dob", 8), "phone": _digits(rows, "phone", 10)}
    keep = np.zeros(len(left), bool)
    for start in range(0, len(left), chunk):
        i, j = left[start : start + chunk], right[start : start + chunk]
        total = np.full(len(i), best_rest)
        for k, (code, present) in codes.items():
            both, same = present[i] & present[j], code[i] == code[j]
            total += np.where(both & same, w[k + "_same"], 0)
            differ = both & ~same
            if k in digits:
                d, ok = digits[k]
                value = np.full(len(i), max(w[k + "_near"], w[k + "_conflict"]))  # odd lengths: best case
                full = np.flatnonzero(differ & ok[i] & ok[j])
                near = _near(d[i[full]], d[j[full]], k == "dob")
                value[full] = np.where(near, w[k + "_near"], w[k + "_conflict"])
                total += np.where(differ, value, 0)
            else:
                total += np.where(differ, w[k + "_conflict"], 0)
        keep[start : start + chunk] = total >= need
    return left[keep], right[keep]


def _once_per_value(values, codes, i, j, fn, width=1):
    """Run fn once for each distinct pair of values, then spread the answers over all pairs."""
    n = len(values)
    unique, back = np.unique(codes[i].astype(np.int64) * n + codes[j], return_inverse=True)
    answers = np.array([fn(values[u // n], values[u % n]) for u in unique.tolist()], dtype=float)
    return answers.reshape(len(unique), width)[back]


def score_pairs(rows, left, right, model, chunk=1_000_000) -> tuple[np.ndarray, np.ndarray]:
    """(score, has enough support to merge without asking?) for every pair."""
    table = {}
    for k in ("name", "dob", "phone", "address", "house", "pin", "locality"):
        text = [" ".join(r[k]) if k == "name" else r[k] for r in rows]
        values, codes = np.unique(np.array(text), return_inverse=True)
        table[k] = values.tolist(), codes, np.array([t != "" for t in text])
    out, supported = np.empty(len(left)), np.zeros(len(left), bool)
    for start in range(0, len(left), chunk):
        i, j = left[start : start + chunk], right[start : start + chunk]
        f = {k: np.zeros(len(i)) for k in FEATURES}
        values, codes, _ = table["name"]
        names = _once_per_value(values, codes, i, j, lambda a, b: compare_names(a.split(), b.split()), 4)
        for n, k in enumerate(("name_best", "name_worst", "name_initial", "name_single")):
            f[k] = names[:, n]
        for k in ("dob", "phone", "house", "pin"):
            values, codes, present = table[k]
            both, same = present[i] & present[j], codes[i] == codes[j]
            f[k + "_same"], differ = both & same, both & ~same
            if k in ("dob", "phone"):
                near, at = np.zeros(len(i), bool), np.flatnonzero(differ)
                if len(at):
                    test = lambda a, b, k=k: is_near(k, a, b)  # noqa: E731
                    near[at] = _near_or_test(values, codes, i[at], j[at], 8 if k == "dob" else 10, test)
                f[k + "_near"], differ = near, differ & ~near
            f[k + "_conflict"] = differ
        for k in ("address", "locality"):
            values, codes, present = table[k]
            f[k] = _once_per_value(values, codes, i, j, compare_text)[:, 0]
            if k == "address":
                f["address_conflict"] = present[i] & present[j] & (f[k] < 0.3)
        evidence = np.column_stack([f[k] for k in FEATURES])
        out[start : start + chunk] = model.score(evidence)
        supported[start : start + chunk] = has_support(evidence)
    return out, supported


def _near_or_test(values, codes, i, j, size, test):
    """Fast digit check for full-length values, the slower exact test for the rest."""
    digits, ok = _digits([{"v": v} for v in values], "v", size)
    a, b = codes[i], codes[j]
    full = ok[a] & ok[b]
    out = np.zeros(len(i), bool)
    out[full] = _near(digits[a[full]], digits[b[full]], size == 8)
    if not full.all():
        out[~full] = _once_per_value(values, codes, i[~full], j[~full], test)[:, 0] > 0
    return out


def contradicts(evidence: np.ndarray) -> np.ndarray:
    """Different birth dates and different names: two people, however much else they share (a family)."""
    return (evidence[:, FEATURES.index("dob_conflict")] == 1) & (evidence[:, FEATURES.index("name_worst")] < 0.3)


def has_support(evidence: np.ndarray) -> np.ndarray:
    """Name and birth date alone never merge automatically: in a college list, strangers share both.
    It also takes a matching phone, or two of house number, street and PIN; otherwise a person decides."""
    f = {k: evidence[:, n] for n, k in enumerate(FEATURES)}
    place = f["house_same"] + (f["address"] > 0.5) + f["pin_same"]
    return (f["phone_same"] + f["phone_near"] > 0) | (place >= 2)


def group(rows, left, right, scores, supported, model) -> list[Merge]:
    where, members, merges, known = list(range(len(rows))), {i: [i] for i in range(len(rows))}, [], {}
    at = np.flatnonzero((scores >= model.auto) & supported)
    strong = zip(scores[at].tolist(), zip(left[at].tolist(), right[at].tolist()))
    for s, (i, j) in sorted(strong, key=lambda t: (-round(t[0], 9), t[1])):
        a, b = sorted((where[i], where[j]))
        if a == b:
            continue
        cross = [(min(x, y), max(x, y)) for x in members[a] for y in members[b]]
        new = [p for p in cross if p not in known]
        if new:
            evidence = np.array([compare(rows[x], rows[y]) for x, y in new])
            known.update(zip(new, ((model.score(evidence) < model.veto) | contradicts(evidence)).tolist()))
        if any(known[p] for p in cross):
            continue
        moved = members.pop(b)
        for x in moved:
            where[x] = a
        members[a] += moved
        merges.append(Merge(a, b, sorted(moved), (i, j), round(s, 4)))
    return merges


def find_duplicates(rows: list[dict], model: Model | None = None, pruning: bool = True) -> Result:
    model = model or Model.load()
    left, right, skipped = candidate_pairs(rows)
    candidates = len(left)
    if pruning and candidates:
        left, right = prune(rows, left, right, model)
    scores, supported = score_pairs(rows, left, right, model) if len(left) else (np.empty(0), np.empty(0, bool))
    merges = group(rows, left, right, scores, supported, model)
    person = np.arange(len(rows))
    for m in merges:
        person[m.moved] = m.kept
    at = np.flatnonzero((scores >= model.review) & (person[left] != person[right]))
    reviews = sorted(((int(left[k]), int(right[k]), round(float(scores[k]), 4)) for k in at), key=lambda r: (-r[2], r))
    stats = {"candidate_pairs": candidates, "scored_pairs": len(left), "skipped_groups": skipped}
    return Result(merges, reviews, stats)
