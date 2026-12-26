# Architecture

```mermaid
flowchart LR
    U[React screen] -->|file, columns, decisions| A[FastAPI]
    A -->|import: queued| P[(PostgreSQL)]
    A -->|file| F[(Uploads)]
    W[Worker] -->|claims an import| P
    F --> W
    W -->|rows, merges, reviews in one transaction| P
```

An import moves through `uploaded → queued → processing → ready → approved`, or ends in `failed` with a reason.
`ready` is a proposal: nothing can be exported until it is approved.

## Finding duplicates (`app/matching.py`)

1. **Blocking.** Only rows that share something, such as a phone, are compared. 3,700 rows give about 76,000 pairs, not 7 million.
2. **Pruning.** A pair is dropped if it could not reach the review cut-off even with a perfect name and address. A test checks no usable pair is lost.
3. **Scoring.** A small logistic model weighs evidence for and against. Its weights are readable in `app/model.json`.
4. **Grouping.** Strong pairs join first. Two fixed rules sit on top of the model:
   - name and birth date alone never merge; a phone, or two of house number, street and PIN, must agree
   - groups never join if two members have different names and different birth dates

## Undo

`source_rows.raw` never changes. `source_rows.person` says who a row belongs to now, and each `merges` line lists the rows
it moved. Undo moves back those rows that are still with the kept person, and records the pair as different people so it
can't be merged again by a later answer.

## Crashes

The worker holds a PostgreSQL advisory lock while it works, and writes everything in one transaction. If it dies, the
database drops the lock and the unfinished transaction, and the next worker starts that import again. After three
crashes the import is set aside.
