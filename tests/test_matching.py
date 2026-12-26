import random

import numpy as np

from app.matching import (
    FEATURES,
    Model,
    candidate_pairs,
    compare,
    explain,
    find_duplicates,
    group,
    prune,
    record,
    score_pairs,
)
from app.similarity import edits, jaro_winkler


def features(a, b):
    return dict(zip(FEATURES, compare(a, b)))


def random_people(n, seed=1):
    r = random.Random(seed)
    names = ["Asha Rao", "A. Rao", "Rao Asha", "Ravi Rao", "Asha", "", "Meena Iyer", "Meena Iyr", "M K Iyer"]
    phones = ["", "9876543210", "9876543201", "987654321", "9000000001"]
    dobs = ["", "20010304", "20010403", "20010305", "2001", "19991231"]
    streets = ["", "12 MG Road", "12 MG Rd", "14 Temple Street", "Lake View"]
    return [
        record(r.choice(names), r.choice(dobs), r.choice(phones), r.choice(streets),
               r.choice(["Adyar", "Adyarr", ""]), r.choice(["600020", "600021", ""]))
        for _ in range(n)
    ]  # fmt: skip


def test_jaro_winkler_published_values():
    assert abs(jaro_winkler("martha", "marhta") - 0.9611) < 1e-3
    assert abs(jaro_winkler("dixon", "dicksonx") - 0.8133) < 1e-3


def test_swapped_neighbours_are_one_mistake():
    assert edits("1234", "1324") == 1
    assert edits("1234", "123") == 1


def test_initial_and_word_order_still_match():
    assert features(record("A. Sharan"), record("Sharan Ahana"))["name_worst"] >= 0.8
    assert features(record("B. Sharan"), record("Ahana Sharan"))["name_worst"] == 0


def test_strangers_with_one_shared_surname_are_not_merged():
    a = record("Harry Nguyen", "19640422", "", "256 Nungara Street", "Clarendon", "3216")
    b = record("April Nguyen", "19741002", "", "2 Wangara Street", "Bomaderry", "3216")
    result = find_duplicates([a, b])
    assert result.merges == [] and result.reviews == []


def test_relatives_sharing_phone_and_address_are_not_merged():
    home = ("9876543210", "12 MG Road", "Adyar", "600020")
    rows = [record("Anjali Kulkarni", "19630806", *home), record("Arjun Kulkarni", "19661109", *home)]
    assert find_duplicates(rows).merges == []


def test_same_person_in_two_formats_is_merged_with_reasons():
    a = record("Ahana Sharan", "20010304", "9876543210", "12 MG Road", "Adyar", "600020")
    b = record("A. Sharan", "20010304", "9876543210", "No. 12, MG Rd", "Adyar", "600020")
    assert len(find_duplicates([a, b]).merges) == 1
    assert "Same phone number" in explain(a, b) and "Name matches using an initial" in explain(a, b)


def test_fast_scoring_equals_the_simple_version():
    rows, model = random_people(300), Model.load()
    left, right, _ = candidate_pairs(rows)
    simple = model.score([compare(rows[i], rows[j]) for i, j in zip(left, right)])
    assert len(left) > 1000
    assert np.allclose(score_pairs(rows, left, right, model, chunk=777)[0], simple)


def test_pruning_never_loses_a_usable_pair():
    rows, model = random_people(300, seed=2), Model.load()
    left, right, _ = candidate_pairs(rows)
    scores, _ = score_pairs(rows, left, right, model)
    kept = set(zip(*(x.tolist() for x in prune(rows, left, right, model))))
    usable = {(i, j) for i, j, s in zip(left.tolist(), right.tolist(), scores) if s >= model.review}
    assert usable and usable <= kept < set(zip(left.tolist(), right.tolist()))


def test_a_vague_row_cannot_chain_two_people_together():
    home = ("9876543210", "12 MG Road", "Adyar", "600020")
    rows = [record("Anjali Kulkarni", "19630806", *home), record("A Kulkarni", "", *home),
            record("Arjun Kulkarni", "19801109", *home)]  # fmt: skip
    model = Model.load()
    merges = group(rows, np.array([0, 1]), np.array([1, 2]), np.array([0.999, 0.998]), np.array([True, True]), model)
    assert [m.pair for m in merges] == [(0, 1)]


def test_a_value_shared_by_everyone_is_skipped():
    rows = [record(dob="19900101") for _ in range(400)]
    left, _, skipped = candidate_pairs(rows)
    assert len(left) == 0 and skipped == 1


def test_empty_input():
    assert find_duplicates([]).merges == []


def test_name_and_birth_date_alone_go_to_a_person():
    a = record("Rahul Sharma", "20040512", "9876543210", "", "Adyar", "600020")
    b = record("Rahul Sharma", "20040512", "9123456780", "", "Adyar", "600041")
    result = find_duplicates([a, b])
    assert result.merges == [] and len(result.reviews) == 1
