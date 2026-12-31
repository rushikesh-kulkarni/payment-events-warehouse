# Verification results

Executed locally with Python 3.12.16. No network or cloud services required.

- `python3 -m unittest discover -s tests -v`: all 7 tests passed.
- Sample demo: 13 input rows, 7 current transactions, 10 retained versions, 2 quarantined.
- Reran the same two sample batches: both reported `replayed: true`, with unchanged state.
- Generated a larger workload with seed 42 and 10,000 synthetic transactions, then
  ingested both CSVs. Reconciled 13,100 source rows.

| Metric | Result |
|---|---:|
| Current transactions | 10,000 |
| Retained versions | 12,500 |
| Duplicate rows | 400 |
| Older versions retained | 205 |
| Rejected rows | 200 |
| Merchant/day/currency report groups | 945 |

The retained version count includes both current-advancing and previously unseen older
versions. No performance or production-readiness claims are made. The CI workflow and
proposed cloud deployment were not executed.
