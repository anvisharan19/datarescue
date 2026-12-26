# Decisions

| Decision | Alternatives | Why |
|---|---|---|
| Prefer missed duplicates over wrong merges | Merge as much as possible | A missed duplicate is untidy; a wrong merge destroys a record |
| Small logistic model with readable weights | Large language model, deep learning | Every merge must be explained, and the same file must always give the same answer |
| PostgreSQL as the job queue | Redis with a job library | One less service to run, and the job and its results commit together |
| Keep rows and record merges | Overwrite rows with merged ones | Undo needs to know exactly what changed |
| Own Jaro-Winkler and edit distance | A library | Short, tested against published values, and easy to explain. Each distinct pair of values is compared once, so speed is fine |
| Show one unclear pair at a time | A table of all pairs | Each answer needs a careful look, and one pair fits on a phone |

## What went wrong

- **Obvious strangers merged.** The first version passed its accuracy target but joined "Harry Nguyen" and "April Nguyen".
  Unrelated words still get a middling similarity, and differences didn't count against a match. Now they do.
- **"Same phone" counted for nothing.** Older test files had no phone column and many duplicates, so the model learned that a
  missing phone suggests a match. Each file now has the same share of duplicates during tuning.
- **One vague row joined two relatives.** "A Kulkarni" matched both Anjali and Arjun. Groups are now checked member by member.
- **The crash test found a matching bug.** Its 20,000 rows had few names and dates and shrank to 5,356 people. Name and birth
  date were enough to merge even with different phones, which would also happen in a college list. A phone or address must
  now agree too, and student-style lists are part of the evaluation.
- **Merging invented an address.** Each field was chosen separately, so one person got the street from one row and the PIN
  from another. Address, area and PIN now always come from the same row.
