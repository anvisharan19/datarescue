from datetime import date

import pytest

from app.cleaning import clean_date, clean_phone, clean_pincode, date_order
from app.mapping import problems, suggest
from app.reading import BadFile, read_rows


@pytest.mark.parametrize("text", ["+91 98765 43210", "098765 43210", "919876543210", "+91-9876543210", "9876543210"])
def test_phone_formats_become_one(text):
    assert clean_phone(text) == ("9876543210", None)


def test_a_number_that_starts_with_91_is_kept():
    assert clean_phone("9198765432") == ("9198765432", None)


@pytest.mark.parametrize("text", ["12345", "1234567890", "98765432101234"])
def test_bad_phone_says_why(text):
    assert text in clean_phone(text)[1]


def test_one_clear_date_settles_the_column():
    assert date_order(["03/04/2001", "25/03/2001"]) == (True, True)
    assert date_order(["03/04/2001", "03/25/2001"]) == (False, True)


def test_no_clear_date_or_mixed_dates_are_reported_as_uncertain():
    assert date_order(["03/04/2001"]) == (True, False)
    assert date_order(["25/03/2001", "03/25/2001"])[1] is False


def test_dates():
    assert clean_date("03/04/2001")[0] == "2001-04-03"
    assert clean_date("03/04/2001", day_first=False)[0] == "2001-03-04"
    assert clean_date("4 Mar 2001")[0] == "2001-03-04"
    assert clean_date("31/02/2001")[1]
    assert clean_date("01/01/2090", today=date(2026, 1, 1))[1]


def test_pincode():
    assert clean_pincode("600 020") == ("600020", None)
    assert clean_pincode("060020")[1]


def test_columns_are_recognised_by_title_and_content():
    rows = [["Asha Rao", "9876543210", "25/03/2001"], ["Ravi Iyer", "9876500000", "01/02/1999"]]
    found = suggest(["Student Name", "Whatsapp No", "Col3"], rows)
    assert {f: v["column"] for f, v in found.items()} == {
        "name": "Student Name",
        "phone": "Whatsapp No",
        "date_of_birth": "Col3",
    }
    assert found["name"]["confidence"] > found["date_of_birth"]["confidence"]


def test_bad_mapping_is_explained():
    assert problems({"phone": "Nope"}, ["Phone"]) == ["No column called 'Nope'", "Choose a column for the name"]


def test_reads_semicolons_old_encoding_and_repeated_headers(tmp_path):
    p = tmp_path / "x.csv"
    p.write_bytes("Name;Name;\nJosé;A;1\n;;\nB;C;2\n".encode("cp1252"))
    assert list(read_rows(p)) == [
        (1, ["Name", "Name (2)", "Column 3"]),
        (2, ["José", "A", "1"]),
        (4, ["B", "C", "2"]),
    ]


def test_a_fake_excel_file_is_refused(tmp_path):
    p = tmp_path / "x.xlsx"
    p.write_bytes(b"not a spreadsheet")
    with pytest.raises(BadFile):
        list(read_rows(p))
