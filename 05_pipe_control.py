import multiprocessing as mp


def _worker_pipe(conn, total_batches):
    messages = []
    for batch_idx in range(1, total_batches + 1):
        cmd = conn.recv()
        if cmd == "STOP":
            break
        messages.append(f"ACK:{cmd}:{batch_idx}")
        conn.send("ACK")
    conn.send("DONE")
    messages.append("DONE")
    conn.close()


def run_pipe_control(total_batches=5):
    ctx = mp.get_context("spawn")
    parent_conn, child_conn = ctx.Pipe()
    proc = ctx.Process(target=_worker_pipe, args=(child_conn, total_batches))
    proc.start()

    log_msgs = []
    for i in range(1, total_batches + 1):
        parent_conn.send(f"BATCH_{i}")
        ack = parent_conn.recv()
        log_msgs.append(f"BATCH_{i}->{ack}")

    final = parent_conn.recv()
    log_msgs.append(final)
    proc.join()
    parent_conn.close()
    return log_msgs