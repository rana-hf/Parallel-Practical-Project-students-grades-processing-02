import csv
import multiprocessing as mp


def _producer(csv_path, queue, batch_size=2_000):
    batch = []
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            scores = [int(row[f"s{i}"]) for i in range(1, 6)]
            if all(0 <= s <= 100 for s in scores):
                batch.append(sum(scores) / len(scores))
                if len(batch) >= batch_size:
                    queue.put(batch)
                    batch = []
    if batch:
        queue.put(batch)
    queue.put(None)


def _consumer(queue, result_queue):
    count = 0
    total = 0.0
    while True:
        item = queue.get()
        if item is None:
            break
        count += len(item)
        total += sum(item)
    result_queue.put((count, total))


def run_queue_pipeline(csv_path="outputs/students.csv"):
    ctx = mp.get_context("spawn")
    q = ctx.Queue(maxsize=8)
    res_q = ctx.Queue(maxsize=1)

    p = ctx.Process(target=_producer, args=(csv_path, q))
    c = ctx.Process(target=_consumer, args=(q, res_q))
    p.start()
    c.start()

    count, total = res_q.get()
    p.join()
    c.join()

    mean = (total / count) if count else 0.0
    return {"count": count, "mean": mean}