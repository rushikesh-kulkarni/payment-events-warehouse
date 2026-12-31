# Payment Events Warehouse

**Incremental ingestion, deduplication, data quality and reconciliation with Python + SQL.**

A local data engineering portfolio demonstration for a hypothetical payment processor.
The data is entirely synthetic; no customer, bank or employer records or code are used.
The runnable implementation uses Python's standard library and SQLite so reviewers can
reproduce it without a cloud account, paid services or third-party dependencies.

## Architecture

```mermaid
flowchart LR
    A[Payment event CSV batches] --> B[Python ingestion]
    B --> C[Batch ledger: SHA-256]
    B --> D[Raw event audit]
    B --> E[Validated version history]
    D --> F[Quarantine]
    E --> G[Latest transaction view]
    G --> H[Daily merchant settlement view]
    C --> I[Reconciliation report]
    F --> I
    H --> I
```

## Run in under a minute

Python 3.10+ is required. Clone or extract this directory and run:

```sh
python3 pipeline.py --db demo.db demo
python3 pipeline.py --db demo.db report
python3 pipeline.py --db demo.db demo       # deliberate replay: no new rows
python3 -m unittest discover -s tests -v
```

On Windows, use `python` instead of `python3` if needed. The schema is initialized on
first run. The input CSVs are already in `data/`. The optional GitHub Actions workflow
is supplied but has not been run on GitHub.

### Larger reproducible run

```sh
python3 generate_data.py generated-data --transactions 10000 --seed 42
python3 pipeline.py --db scale.db ingest generated-data/batch_01.csv generated-data/batch_02.csv
python3 pipeline.py --db scale.db report
```

Choose a new destination for each generation; the generator will not overwrite input files.
Use a fresh database to compare runs, or reuse the same database to test retry behavior.

## What happens to the 13 sample rows?

| Audit outcome | Batch 1 | Batch 2 |
|---|---:|---:|
| New version advancing current state | 5 | 4 |
| Duplicate version (same canonical payload) | 0 | 1 |
| Previously unseen older version (retained) | 0 | 1 |
| Invalid or conflicting payload (quarantined) | 0 | 2 |
| **Input rows** | **5** | **8** |

The resulting database contains **7 current transactions**, **10 retained versions**
and **2 quarantined records**. Replaying the same file, even under another filename,
returns its original audit counts and leaves the warehouse unchanged.

The daily settled summary includes:

| UTC event date | Merchant | Currency | Settled rows | Amount (minor units) |
|---|---|---|---:|---:|
| 2026-12-19 | M003 | EUR | 1 | 4500 |
| 2026-12-20 | M001 | INR | 2 | 37500 |
| 2026-12-21 | M001 | INR | 1 | 5200 |
| 2026-12-21 | M002 | USD | 1 | 3900 |
| 2026-12-22 | M001 | INR | 1 | 3000 |

For example, TX004 was settled in batch 1 and reversed in batch 2. It is absent
from the final settled view. TX006 arrives late and updates an earlier event date.
TX003's older version is preserved but cannot overwrite version 2. Currency amounts
are integers in minor units and **never summed across currencies**.

## Core design decisions

- **Idempotency:** file digest prevents identical-batch replay; the composite
  `(transaction_id, version)` key handles duplicates across different files.
- **Late arrivals and corrections:** the current state comes from max source version,
  not ingestion time. Older unseen versions remain in history.
- **Data quality:** invalid IDs, timestamps, unsupported currencies, statuses, amounts,
  malformed row lengths and conflicting same-version payloads are rejected or quarantined.
  A bad header or malformed CSV aborts the whole batch.
- **Auditability:** every parsed row has a recorded disposition and raw payload. Batch
  counters reconcile to total parsed input. The database commits rows, the ledger and
  audit together. SQLite's write lock serializes the demo's writers.
- **Analytics:** the current-state views recompute from canonical versions, avoiding
  stale aggregates after late events and reversals.

## Repository layout

```
pipeline.py             CLI, validation, atomic ingestion, reporting
generate_data.py        deterministic synthetic data generator
data/                   two auditable example batches
sql/schema.sql          tables, indexes and SQL reporting views
tests/test_pipeline.py  correctness and replay/rollback tests
docs/cloud-design.md    production architecture discussion (not deployed)
docs/interview.md       design walkthrough and tradeoffs
.github/workflows/      optional automated test configuration
```

## Scope and limitations

This is a versioned **payment state snapshot**, not a double-entry accounting ledger or
a production system. The provider is assumed to assign monotonic versions per transaction;
same-version contradictory records are quarantined, not silently resolved. A source
contract should establish version authority and allowed transitions. The demo validates
field values but does not enforce a full payment lifecycle state machine. The reporting date
is the supplied business event date in UTC, not necessarily a bank's settlement date.
The generator and sample use only INR, USD and EUR. SQLite is a convenient local reference
implementation, not proof of Snowflake, ADF, Spark, financial compliance, throughput or
production availability. For a proposed cloud design, see [cloud-design.md](docs/cloud-design.md).
