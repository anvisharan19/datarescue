# Repeating the accuracy results

```bash
pip install -r evaluation/requirements.txt
python -m evaluation.make_contacts      # makes the four contact lists
python -m evaluation.check_accuracy     # writes evaluation/results.json
python -m evaluation.check_speed        # pruning changes nothing; add row counts to time larger lists
```

`python -m evaluation.tune` rebuilds `app/model.json`. It also needs two public FEBRL files, saved in `evaluation/data/`:
[dataset2.csv](https://raw.githubusercontent.com/J535D165/recordlinkage/master/recordlinkage/datasets/febrl/dataset2.csv) and
[dataset3.csv](https://raw.githubusercontent.com/J535D165/recordlinkage/master/recordlinkage/datasets/febrl/dataset3.csv)
(from the BSD-licensed `recordlinkage` project).

**Rules for the sealed lists:** `tune.py` never opens them. Whenever a matching rule changed after a sealed list had been
scored, new sealed people were generated with a new seed. The sealed lists share the generator with the development
lists, so they test new people, not new kinds of mess.
