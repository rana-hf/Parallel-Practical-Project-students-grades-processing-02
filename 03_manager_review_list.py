import csv
import multiprocessing as mp
import os
from pathlib import Path


def _find_borderline(rows):
    flagged = []
    for sid, scores in rows:
        if not all(0 <= s <= 100 for s in scores):
            continue
        avg = sum(scores) / len(scores)
        if 48.0 <= avg < 50.0:
            flagged.append((sid, round(avg, 2), "BORDERLINE_REVIEW"))
    return flagged


def run_manager_review(
    out_csv="outputs/flagged_students.csv",
    csv_path="outputs/students.csv",
    workers=2,
    chunk_size=10_000,
):
    rows = []
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            sid = int(row["student_id"])
            scores = [int(row[f"s{i}"]) for i in range(1, 6)]
            rows.append((sid, scores))

    chunk_size = max(1, int(chunk_size))
    chunks = [rows[i : i + chunk_size] for i in range(0, len(rows), chunk_size)]
    workers = max(1, min(int(workers or 1), os.cpu_count() or 2))

    if workers == 1 or len(chunks) <= 1:
        parts = [_find_borderline(c) for c in chunks]
    else:
        ctx = mp.get_context("spawn")
        with ctx.Pool(processes=workers) as pool:
            parts = pool.map(_find_borderline, chunks)

    flagged = [item for sub in parts for item in sub]

    out_path = Path(out_csv)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["student_id", "avg", "status"])
        writer.writerows(flagged)

    return flagged