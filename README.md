# DataRescue

[![CI](https://github.com/anvisharan19/datarescue/actions/workflows/ci.yml/badge.svg)](https://github.com/anvisharan19/datarescue/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Cleans messy contact spreadsheets and merges duplicate people safely. Every merge has a reason and can be undone.**

College clubs and small offices collect the same person several times: "Ananya Menon, +91 98765 43210" in one form and
"A. Menon, 098765 43210" in the next. Removing exact copies misses these. Guessing loosely is worse, because a wrong
merge quietly destroys somebody's record.

DataRescue merges only when the evidence is strong, asks a person about unclear pairs, and never changes the original rows.

> **Status:** works end to end on your own computer. There is no hosted version yet.

![A messy list is uploaded, two unclear pairs are answered, one merge is undone, and the clean list is approved](docs/demo.gif)

## What it does

- Reads CSV and Excel files and suggests what each column holds, with a confidence
- Cleans Indian phone numbers, PIN codes, names and dates, and works out DD/MM or MM/DD from the whole column
- Explains every bad cell by row, and keeps the original value
- Merges duplicates across initials, word order, typos and formats, with plain-language reasons
- Keeps relatives who share a phone and address apart when their names and birth dates differ
- Shows unclear pairs side by side with only the differing characters marked, and lets you take back an answer
- Undoes any merge, in any order, even after later merges
- Exports only after approval
- Finishes an import after its worker is killed, with nothing lost or doubled

## Results

Measured on made-up Indian contact lists whose names, streets and areas were never used in tuning.

| List | Rows | Duplicates found by exact match | Found automatically | Automatic merges correct | Pairs sent to a person |
|---|---|---|---|---|---|
| Contacts, all ages | 3,678 | 40.1% | **86.9%** | **99.6%** (6 of 1,561 wrong) | 300 |
| Students, born within 3 years | 3,716 | 42.4% | **88.6%** | **99.9%** (2 of 1,601 wrong) | 336 |

"Exact match" is a strong baseline: same name and same birth date or phone, after the same cleaning.
All results, including the public FEBRL files used in tuning, are in [evaluation/results.json](evaluation/results.json).

## Quick start

Needs Docker.

```bash
git clone https://github.com/anvisharan19/datarescue.git
cd datarescue
docker compose up -d --build --wait api worker
```

Open http://localhost:8110 and choose **Try the sample list**. It has 18 rows with clear duplicates, two pairs to decide,
relatives who share a phone, and cells that can't be read. The API is described at http://localhost:8110/docs.

## Tests

```bash
docker compose run --rm --build tests     # style check and server tests, on a real PostgreSQL
docker compose build api                  # type check, web tests and build
python scripts/crash_test.py              # kills the real worker mid-import and compares the results
```

To repeat the accuracy results, see [evaluation/README.md](evaluation/README.md).

## Tech stack

Python, FastAPI, PostgreSQL, NumPy, React, TypeScript, Docker, GitHub Actions. scikit-learn is used for tuning only.

[Architecture](docs/architecture.md) · [Decisions](docs/decisions.md)

## Limits

- The Indian test lists are generated. Real spreadsheets will be messier, so expect lower numbers until it is tested on them.
- Built for lists of people, up to 100,000 rows and 20 MB by default.
- A value shared by more than 300 rows is not used to look for pairs, so a duplicate linked only by it is missed. The report counts these.
- There are no user accounts yet. It listens only on your own computer; don't put it on the internet as it is.

## Author

Ahana Sharan · [GitHub](https://github.com/anvisharan19)
