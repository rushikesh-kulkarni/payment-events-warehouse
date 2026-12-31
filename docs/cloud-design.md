# Proposed Azure + Snowflake deployment

This is a design discussion for migrating the tested local reference pipeline.
Cloud components, SQL dialect changes, permissions, and operational behavior require
separate implementation and testing. No cloud resources were provisioned.

| Local implementation | Proposed cloud counterpart |
|---|---|
| CSV files and content digest | ADLS Gen2 immutable landing paths, blob metadata, file ledger |
| Python CLI | Azure Data Factory orchestrates a parameterized batch load |
| Raw audit table | Snowflake raw/staging table with batch ID, file and row provenance |
| Validation and rejection | Staging validation SQL and quarantine table |
| Version history | Curated transaction-version fact table |
| Current transaction and daily views | SQL views or incrementally maintained models |
| Batch report | Pipeline run metrics and alerts, freshness and reconciliation checks |

## Proposed load flow

1. Acquire an orchestration lock or single-writer lease for a source partition.
   Register a stable batch ID derived from immutable file contents (or a verified
   manifest digest). Retry exactly the same source object, not a mutated path.
2. Land the full source batch; load into staging with row provenance. Validate schema,
   required fields, source versions, monetary representation and timestamps.
3. Identify duplicates and conflicts *within* staging and against curated version history.
   For conflicting payloads on a key, quarantine the conflict set before merging. Stage
   one canonical row per nonconflicting source key; record every source row's disposition.
4. In the curated transaction, insert unseen `(transaction_id, version)` keys rather
   than overwriting historical records. Update reconciliation and batch status atomically
   where supported by the chosen operations; design recovery for staging/commit failures.
5. Expose current state via a max-version window; partition/prune by relevant dates
   and refresh impacted dates when late events or reversals arrive.
6. Check that input counts account for every row; alert on quarantine increases,
   freshness SLA breaches or count discrepancies. Apply least-privilege roles,
   managed identity/secrets management, encryption and retention controls.

Illustrative queries (adapt types and identifier names to the deployed warehouse):

```sql
-- Curated state: source version, not processing time, defines the winner.
SELECT transaction_id, version, event_time, merchant_id, currency, amount_minor, status
FROM transaction_versions
QUALIFY ROW_NUMBER() OVER (
  PARTITION BY transaction_id ORDER BY version DESC
) = 1;

-- Input reconciliation per finished batch.
SELECT batch_id, total, inserted, duplicate, stale, rejected
FROM batch_audit
WHERE total <> inserted + duplicate + stale + rejected;

-- One source row per key must be staged before MERGE.
-- Do not rely on relational uniqueness constraints alone for concurrency;
-- serialize writers or design and test conflict-safe orchestration.
```

## Scale and operations

Replace per-row Python validation/lookups with set-based staging and deduplication;
use appropriate warehouse sizing and bulk-loading strategy, and benchmark actual volumes.
Use a durable source manifest and replay procedures. Cost, latency and correctness need
measurement on representative data. A partitioned streaming variant could use an event
bus plus checkpointing and the same keyed deduplication model; exactly-once *effects*
depend on sink behavior and recovery, not a marketing guarantee.
