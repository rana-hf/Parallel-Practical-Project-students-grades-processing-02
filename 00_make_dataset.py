import csv
import random
from pathlib import Path


def make_dataset(out_path="students.csv", total_rows=40_000, seed=42):
    total_rows = max(1, int(total_rows))
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)

    # نحط 3 سجلات خارج المدى لو العدد يسمح (أو نوزعهم نسبياً)
    outlier_ids = {sid for sid in (108, 402, 999) if sid <= total_rows}
    if not outlier_ids and total_rows >= 3:
        outlier_ids = {1, max(1, total_rows // 2), total_rows}

    batch_size = 5_000
    rows_buffer = []

    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["student_id", "s1", "s2", "s3", "s4", "s5"])

        for student_id in range(1, total_rows + 1):
            scores = [rng.randint(0, 100) for _ in range(5)]
            if student_id in outlier_ids:
                scores[0] = 120
            rows_buffer.append([student_id, *scores])

            if len(rows_buffer) >= batch_size:
                writer.writerows(rows_buffer)
                rows_buffer.clear()

        if rows_buffer:
            writer.writerows(rows_buffer)

    return str(path)


def main():
    saved = make_dataset("students.csv", total_rows=40_000)
    print(f"Saved {saved} with 40,000 rows.")


if __name__ == "__main__":
    main()