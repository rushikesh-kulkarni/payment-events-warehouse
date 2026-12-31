"""Portable, deterministic payment-event ingestion demonstration (Python + SQLite)."""
import argparse
import csv
import hashlib
import io
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FIELDS = ("transaction_id", "version", "event_time", "merchant_id", "currency",
          "amount_minor", "status")
CURRENCIES = {"INR", "USD", "EUR"}  # demo's supported 2-decimal currencies
STATUSES = {"AUTHORIZED", "SETTLED", "REVERSED"}


def connect(db):
    con = sqlite3.connect(db, timeout=30)
    con.row_factory = sqlite3.Row
    con.executescript((ROOT / "sql/schema.sql").read_text())
    return con


def validate(row):
    if set(row) != set(FIELDS) or any(row[f] is None for f in FIELDS):
        raise ValueError("wrong column count")
    txn, version, time, merchant, currency, amount, status = (row[f].strip() for f in FIELDS)
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", txn):
        raise ValueError("invalid transaction_id")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", merchant):
        raise ValueError("invalid merchant_id")
    if not re.fullmatch(r"[0-9]{1,9}", version) or int(version) < 1:
        raise ValueError("invalid version")
    if not re.fullmatch(r"[0-9]{1,12}", amount) or int(amount) < 1:
        raise ValueError("invalid amount_minor")
    if currency not in CURRENCIES:
        raise ValueError("unsupported currency")
    if status not in STATUSES:
        raise ValueError("invalid status")
    try:
        parsed = datetime.fromisoformat(time.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise ValueError("timezone required")
        # fixed-width representation makes lexical ordering chronological
        time = parsed.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")
    except (ValueError, OverflowError):
        raise ValueError("invalid timezone-aware event_time") from None
    return txn, int(version), time, merchant, currency, int(amount), status


def ingest(con, path):
    """Atomic ingestion: source-file digest identifies retries; event keys identify duplicates."""
    content = Path(path).read_bytes()
    batch_id = hashlib.sha256(content).hexdigest()
    reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig"), newline=""), strict=True)
    if reader.fieldnames != list(FIELDS):
        raise ValueError("unexpected header; entire batch rejected before commit")
    counts = dict(total=0, inserted=0, duplicate=0, stale=0, rejected=0)
    with con:
        con.execute("BEGIN IMMEDIATE")
        old = con.execute("SELECT * FROM batches WHERE batch_id=?", (batch_id,)).fetchone()
        if old:
            return {"batch_id": batch_id, "replayed": True,
                    **{key: old[key] for key in counts}}
        con.execute("INSERT INTO batches(batch_id,filename,loaded_at) VALUES(?,?,?)",
                    (batch_id, Path(path).name, datetime.now(timezone.utc).isoformat()))
        for number, row in enumerate(reader, start=2):
            counts["total"] += 1
            reason = None
            # Preserve malformed rows too; JSON array of key/value pairs supports extra columns.
            payload = json.dumps(list(row.items()), ensure_ascii=False)
            try:
                record = validate(row)
            except ValueError as exc:
                outcome, reason = "rejected", str(exc)
            else:
                prior = con.execute(
                    "SELECT transaction_id,version,event_time,merchant_id,currency,amount_minor,status "
                    "FROM transaction_versions WHERE transaction_id=? AND version=?", record[:2]
                ).fetchone()
                if prior is not None:
                    if tuple(prior) == record:
                        outcome = "duplicate"
                    else:
                        outcome, reason = "rejected", "conflicting payload for existing transaction/version"
                else:
                    latest = con.execute("SELECT MAX(version) FROM transaction_versions WHERE transaction_id=?",
                                         (record[0],)).fetchone()[0]
                    con.execute("INSERT INTO transaction_versions VALUES(?,?,?,?,?,?,?,?)",
                                (*record, batch_id))
                    # A previously unseen older version is retained for audit but cannot replace latest.
                    outcome = "stale" if latest is not None and record[1] < latest else "inserted"
            counts[outcome] += 1
            con.execute("INSERT INTO raw_events VALUES(?,?,?,?,?)",
                        (batch_id, number, payload, outcome, reason))
        assert counts["total"] == sum(counts[k] for k in ("inserted","duplicate","stale","rejected"))
        con.execute("UPDATE batches SET total=?,inserted=?,duplicate=?,stale=?,rejected=? WHERE batch_id=?",
                    (*counts.values(), batch_id))
    return {"batch_id": batch_id, "replayed": False, **counts}


def report(con):
    return {
        "batches": [dict(r) for r in con.execute(
            "SELECT filename,total,inserted,duplicate,stale,rejected FROM batches ORDER BY loaded_at")],
        "latest_transactions": con.execute("SELECT COUNT(*) FROM current_transactions").fetchone()[0],
        "retained_versions": con.execute("SELECT COUNT(*) FROM transaction_versions").fetchone()[0],
        "quarantined_rows": con.execute("SELECT COUNT(*) FROM quarantine").fetchone()[0],
        "daily_settlements": [dict(r) for r in con.execute(
            "SELECT * FROM daily_settlements ORDER BY event_date,merchant_id,currency")],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default="warehouse.db", help="local SQLite database")
    commands = parser.add_subparsers(dest="command", required=True)
    load = commands.add_parser("ingest", help="ingest one or more CSV files")
    load.add_argument("files", nargs="+")
    commands.add_parser("report", help="print current warehouse metrics")
    commands.add_parser("demo", help="load the two included synthetic example batches")
    args = parser.parse_args()
    con = connect(args.db)
    try:
        if args.command in {"demo", "ingest"}:
            paths = sorted((ROOT / "data").glob("batch_*.csv")) if args.command == "demo" else args.files
            print(json.dumps([ingest(con, p) for p in paths], indent=2))
        if args.command in {"demo", "report"}:
            print(json.dumps(report(con), indent=2))
    finally:
        con.close()


if __name__ == "__main__":
    main()
