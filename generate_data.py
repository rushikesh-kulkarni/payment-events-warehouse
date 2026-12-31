"""Generate reproducible, entirely synthetic payment batches for a larger local run."""
import argparse
import csv
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from pipeline import FIELDS


def generate(output, count=10_000, seed=42):
    if count < 10:
        raise ValueError("count must be at least 10")
    rng = random.Random(seed)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    paths = [output / "batch_01.csv", output / "batch_02.csv"]
    # Never overwrite files; generate into a fresh destination.
    if any(p.exists() for p in paths):
        raise FileExistsError("choose a new output directory")
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    first, second = [], []
    for i in range(count):
        timestamp = (start + timedelta(seconds=rng.randrange(7*86400))).isoformat().replace("+00:00","Z")
        row = [f"SYN{i:08d}",1,timestamp,f"M{rng.randrange(1,51):03d}",
               rng.choice(["INR","USD","EUR"]),rng.randrange(100,50_000),"AUTHORIZED"]
        if i % 10 == 0:
            # First appearance in later batch despite an older business event timestamp.
            second.append(row)
        else:
            first.append(row)
        if i % 4 == 0:
            updated = row.copy()
            updated[1], updated[-1] = 2, "SETTLED"
            second.append(updated)
        if i % 25 == 0:
            second.append(row.copy())
        if i % 50 == 0:
            bad = row.copy()
            bad[0], bad[5] = f"INVALID{i}", -1
            second.append(bad)
    rng.shuffle(second)
    for path, rows in zip(paths,(first,second)):
        with path.open("x", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(FIELDS)
            writer.writerows(rows)
    return paths


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", help="new directory for generated CSV files")
    parser.add_argument("--transactions", type=int, default=10_000)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    for path in generate(args.output,args.transactions,args.seed):
        print(path)
