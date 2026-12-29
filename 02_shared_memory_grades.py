import csv
import multiprocessing as mp
import os


def _grade_letter(avg):
    if avg >= 85:
        return "A"
    if avg >= 75:
        return "B"
    if avg >= 65:
        return "C"
    if avg >= 50:
        return "D"
    return "F"


def _count_chunk(rows):
    counts = {"A": 0, "B": 0, "C": 0, "D": 0, "F": 0}
    valid_count = 0
    for scores in rows:
        if all(0 <= s <= 100 for s in scores):
            avg = sum(scores) / len(scores)
            counts[_grade_letter(avg)] += 1
            valid_count += 1
    return counts, valid_count


def run_shared_memory(csv_path="outputs/students.csv", workers=2, chunk_size=10_000):
    rows = []
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append([int(row[f"s{i}"]) for i in range(1, 6)])

    chunk_size = max(1, int(chunk_size))
    chunks = [rows[i : i + chunk_size] for i in range(0, len(rows), chunk_size)]
    workers = max(1, min(int(workers or 1), os.cpu_count() or 2))

    if workers == 1 or len(chunks) <= 1:
        partials = [_count_chunk(c) for c in chunks]
    else:
        ctx = mp.get_context("spawn")
        with ctx.Pool(processes=workers) as pool:
            partials = pool.map(_count_chunk, chunks)

    dist = {"A": 0, "B": 0, "C": 0, "D": 0, "F": 0}
    valid_total = 0
    for c_dist, c_valid in partials:
        for k, v in c_dist.items():
            dist[k] += v
        valid_total += c_valid

    invariant_ok = sum(dist.values()) == valid_total
    return {
        "distribution": dist,
        "valid_total": valid_total,
        "invariant_ok": invariant_ok,
    }