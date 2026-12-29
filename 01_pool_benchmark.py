import concurrent.futures
import csv
import json
import multiprocessing as mp
import os
import time
from pathlib import Path


def load_students(csv_path="students.csv", quarantine_path="quarantine.csv"):
    valid = []
    quarantined = []

    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            sid = int(row["student_id"])
            scores = [int(row[f"s{i}"]) for i in range(1, 6)]
            if all(0 <= s <= 100 for s in scores):
                valid.append((sid, scores))
            else:
                quarantined.append((sid, scores, "score_out_of_range"))

    q_path = Path(quarantine_path)
    q_path.parent.mkdir(parents=True, exist_ok=True)
    with q_path.open("w", newline="", encoding="utf-8") as qf:
        writer = csv.writer(qf)
        writer.writerow(["student_id", "reason", "scores"])
        for sid, scores, reason in quarantined:
            writer.writerow([sid, reason, str(scores)])

    return valid, quarantined


def process_chunk(chunk):
    passed = 0
    total_avg = 0.0
    for _, scores in chunk:
        avg = sum(scores) / len(scores)
        total_avg += avg
        if avg >= 50:
            passed += 1
    return len(chunk), passed, total_avg


def _run_parallel_with_timeout(chunks, workers, timeout_sec=15):
    # نجرب forkserver الأول لأنه أنضف من fork مع threads، ومع timeout عشان مفيش تعليق أبدي
    contexts_to_try = []
    if os.name == "posix":
        for method in ("forkserver", "spawn"):
            try:
                contexts_to_try.append(mp.get_context(method))
            except ValueError:
                pass
    else:
        contexts_to_try.append(mp.get_context("spawn"))

    last_err = "no_context"
    for ctx in contexts_to_try:
        try:
            with concurrent.futures.ProcessPoolExecutor(
                max_workers=workers, mp_context=ctx
            ) as ex:
                futures = [ex.submit(process_chunk, c) for c in chunks]
                results = [f.result(timeout=timeout_sec) for f in futures]
            return results, f"process_pool:{ctx.get_start_method()}", None
        except Exception as exc:
            last_err = f"{ctx.get_start_method()}: {type(exc).__name__}: {exc}"

    # Fallback فوري جوه نفس الـ process عشان الـ dashboard يرجع نتيجة وميعلّقش
    results = [process_chunk(c) for c in chunks]
    return results, "sequential_fallback", last_err


def run_benchmark(
    csv_path="students.csv",
    chunk_size=10_000,
    workers=None,
    out_dir=".",
    preloaded=None,
    timeout_sec=15,
):
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    if preloaded is not None:
        valid_students, quarantined = preloaded
    else:
        valid_students, quarantined = load_students(csv_path, out_path / "quarantine.csv")

    chunk_size = max(1, int(chunk_size))
    chunks = [
        valid_students[i : i + chunk_size]
        for i in range(0, len(valid_students), chunk_size)
    ]

    max_cpus = os.cpu_count() or 2
    workers = max(1, min(int(workers or max_cpus), max(1, len(chunks))))

    t0 = time.perf_counter()
    _ = [process_chunk(c) for c in chunks]
    seq_time = time.perf_counter() - t0

    t1 = time.perf_counter()
    if workers == 1 or len(chunks) <= 1:
        par_results = [process_chunk(c) for c in chunks]
        mode = "single_worker"
        fallback_reason = None
    else:
        par_results, mode, fallback_reason = _run_parallel_with_timeout(
            chunks, workers=workers, timeout_sec=timeout_sec
        )
    par_time = time.perf_counter() - t1

    total_valid = sum(r[0] for r in par_results)
    total_passed = sum(r[1] for r in par_results)
    overall_avg = (sum(r[2] for r in par_results) / total_valid) if total_valid else 0.0
    speedup = (seq_time / par_time) if par_time > 0 else 0.0

    summary = {
        "workers": workers,
        "chunk_size": chunk_size,
        "execution_mode": mode,
        "fallback_reason": fallback_reason,
        "total_rows_seen": total_valid + len(quarantined),
        "valid_students": total_valid,
        "quarantined_count": len(quarantined),
        "passed": total_passed,
        "overall_avg": round(overall_avg, 2),
        "seq_sec": round(seq_time, 4),
        "par_sec": round(par_time, 4),
        "speedup": round(speedup, 2),
    }
    (out_path / "benchmark_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    return summary


if __name__ == "__main__":
    print(run_benchmark())
