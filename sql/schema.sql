PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS batches (
  batch_id TEXT PRIMARY KEY, filename TEXT NOT NULL, loaded_at TEXT NOT NULL,
  total INTEGER NOT NULL DEFAULT 0, inserted INTEGER NOT NULL DEFAULT 0,
  duplicate INTEGER NOT NULL DEFAULT 0, stale INTEGER NOT NULL DEFAULT 0,
  rejected INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS raw_events (
  batch_id TEXT NOT NULL REFERENCES batches(batch_id), row_number INTEGER NOT NULL,
  payload TEXT NOT NULL, outcome TEXT NOT NULL CHECK(outcome IN ('inserted','duplicate','stale','rejected')),
  reason TEXT, PRIMARY KEY(batch_id,row_number)
);
CREATE TABLE IF NOT EXISTS transaction_versions (
  transaction_id TEXT NOT NULL, version INTEGER NOT NULL CHECK(version > 0),
  event_time TEXT NOT NULL, merchant_id TEXT NOT NULL, currency TEXT NOT NULL,
  amount_minor INTEGER NOT NULL CHECK(amount_minor > 0),
  status TEXT NOT NULL CHECK(status IN ('AUTHORIZED','SETTLED','REVERSED')),
  batch_id TEXT NOT NULL REFERENCES batches(batch_id),
  PRIMARY KEY(transaction_id,version)
);
CREATE INDEX IF NOT EXISTS idx_versions_time ON transaction_versions(event_time);
CREATE VIEW IF NOT EXISTS current_transactions AS
SELECT t.* FROM transaction_versions t
JOIN (SELECT transaction_id,MAX(version) AS version FROM transaction_versions GROUP BY transaction_id) latest
  ON latest.transaction_id=t.transaction_id AND latest.version=t.version;
CREATE VIEW IF NOT EXISTS daily_settlements AS
SELECT substr(event_time,1,10) AS event_date, merchant_id, currency,
       COUNT(*) AS settled_count, SUM(amount_minor) AS settled_amount_minor
FROM current_transactions WHERE status='SETTLED'
GROUP BY event_date,merchant_id,currency;
CREATE VIEW IF NOT EXISTS quarantine AS
SELECT batch_id,row_number,payload,reason FROM raw_events WHERE outcome='rejected';
