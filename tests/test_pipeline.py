import csv
import tempfile
import unittest
from pathlib import Path
from pipeline import ROOT, FIELDS, connect, ingest, report


class PipelineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.con = connect(Path(self.tmp.name) / "warehouse.db")

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def load_samples(self):
        return [ingest(self.con, ROOT / "data" / f"batch_0{i}.csv") for i in (1,2)]

    def test_reconciliation_and_latest_state(self):
        first, second = self.load_samples()
        self.assertEqual((first["total"],first["inserted"]), (5,5))
        self.assertEqual([second[k] for k in ("total","inserted","duplicate","stale","rejected")],
                         [8,4,1,1,2])
        r = report(self.con)
        self.assertEqual((r["latest_transactions"],r["retained_versions"],r["quarantined_rows"]),
                         (7,10,2))
        self.assertEqual(r["daily_settlements"], [
            dict(event_date="2026-12-19",merchant_id="M003",currency="EUR",settled_count=1,settled_amount_minor=4500),
            dict(event_date="2026-12-20",merchant_id="M001",currency="INR",settled_count=2,settled_amount_minor=37500),
            dict(event_date="2026-12-21",merchant_id="M001",currency="INR",settled_count=1,settled_amount_minor=5200),
            dict(event_date="2026-12-21",merchant_id="M002",currency="USD",settled_count=1,settled_amount_minor=3900),
            dict(event_date="2026-12-22",merchant_id="M001",currency="INR",settled_count=1,settled_amount_minor=3000),
        ])

    def test_same_content_replay_and_different_filename(self):
        self.load_samples()
        before = report(self.con)
        copy = Path(self.tmp.name) / "renamed.csv"
        copy.write_bytes((ROOT / "data/batch_02.csv").read_bytes())
        self.assertTrue(ingest(self.con, copy)["replayed"])
        self.assertEqual(report(self.con), before)

    def test_late_version_does_not_replace_latest(self):
        self.load_samples()
        current = self.con.execute("SELECT version,status FROM current_transactions WHERE transaction_id='TX003'").fetchone()
        self.assertEqual(tuple(current),(2,"SETTLED"))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM transaction_versions WHERE transaction_id='TX003'").fetchone()[0],2)

    def test_bad_header_leaves_no_batch(self):
        path = Path(self.tmp.name) / "bad.csv"
        path.write_text("bad,header\n1,2\n")
        with self.assertRaises(ValueError):
            ingest(self.con,path)
        self.assertEqual(report(self.con)["batches"],[])

    def test_invalid_csv_rolls_back_all_rows(self):
        path = Path(self.tmp.name) / "broken.csv"
        path.write_text(",".join(FIELDS)+"\nTX123,1,2026-12-20T01:00:00Z,M001,INR,1,SETTLED\n\"unterminated")
        with self.assertRaises(csv.Error):
            ingest(self.con,path)
        self.assertEqual(report(self.con)["batches"],[])
        self.assertEqual(report(self.con)["retained_versions"],0)

    def test_timezone_normalization_and_quarantine_reason(self):
        self.load_samples()
        self.assertEqual(self.con.execute("SELECT event_time FROM current_transactions WHERE transaction_id='TX008'").fetchone()[0],
                         "2026-12-22T07:00:00.000000Z")
        reasons = {r[0] for r in self.con.execute("SELECT reason FROM quarantine")}
        self.assertEqual(reasons,{"conflicting payload for existing transaction/version","invalid amount_minor"})

    def test_row_level_duplicate_from_changed_batch(self):
        self.load_samples()
        path = Path(self.tmp.name) / "different.csv"
        path.write_text(",".join(FIELDS)+"\nTX002,1,2026-12-20T09:05:00+00:00,M001,INR,25000,SETTLED\n")
        result = ingest(self.con,path)
        self.assertEqual(result["duplicate"],1)
        self.assertFalse(result["replayed"])
        self.assertEqual(report(self.con)["retained_versions"],10)


if __name__ == "__main__":
    unittest.main()
