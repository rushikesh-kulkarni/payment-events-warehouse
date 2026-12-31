# Interview walkthrough

Review and run the project before presenting it. Describe it as a personal,
AI-assisted prototype built with synthetic data, not as previous employer work
or an actual Azure/Snowflake deployment.

## 60-second explanation

The pipeline models incoming payment-state events. Files can be replayed and events
can arrive out of order. I use a file digest as the batch identity and a transaction
ID plus source version as the event identity. The raw audit records every parsed
input row; invalid records go to quarantine. Valid versions are stored immutably,
and current state is derived from the highest version. Daily merchant settlements
are grouped by currency and event date. The sample demonstrates idempotent retries,
late arrivals, reversals, conflicting versions and atomic rollback, with automated tests.

## Questions to be ready for

**Why not use the event timestamp as a watermark?** Late arrivals can have an earlier
business timestamp; a timestamp-only incremental filter would miss them. Source
version defines the state of one transaction. A manifest controls ingestion.

**Why deduplicate at file and event levels?** An identical file might be retried;
a distinct file can still contain events from an earlier one. One key doesn't solve both.

**What happens after a crash?** In this reference implementation, all database writes
for a file occur in a single transaction. When a parse/database exception occurs,
the batch is rolled back. Retry recomputes the digest and checks the ledger.

**Why keep old versions?** Auditability, correction history and replay/debugging.
The curated state always selects the highest version. An unseen older version is stored
without overwriting current state.

**How do you handle money?** Integer minor units avoid binary floating point rounding.
Currencies are separate groups; conversion needs explicit reference rates and dates.

**What's the largest production limitation?** SQLite and row-by-row lookups suit a
small reproducible reference, not a distributed warehouse. For bulk workloads use
set-based staging, deduplication, a single-writer orchestration strategy, and
profile the load/merge and reporting SLA with representative data.

**What happens on conflicting same-version payloads?** The existing accepted record is
preserved; the conflicting record is quarantined. Production should define an upstream
authority and conflict recovery policy; arrival-order-dependent conflicts aren't silently fixed.

**How would you implement this on Azure/Snowflake?** Refer to the proposed design.
Describe how you'd adapt ingestion, staging, set-based merges, orchestration and alerts;
don't claim you deployed or benchmarked cloud resources for this project.

## Practice

1. Run the demo, rerun it and verify unchanged row counts.
2. Add a new CSV with version 3 of TX004; see how reporting changes.
3. Generate 10,000 synthetic transactions and compare reported batch counts.
4. Explain how current-state settlement differs from a financial accounting ledger.
