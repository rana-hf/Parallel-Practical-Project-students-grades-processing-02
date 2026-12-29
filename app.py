import csv
import importlib.util
import json
import os
import sys
from pathlib import Path
import matplotlib.pyplot as plt
import streamlit as st

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

DATA_DIR = BASE_DIR / "outputs"
DATA_DIR.mkdir(exist_ok=True)
st.set_page_config(page_title="Parallel Grades Dashboard", layout="wide")


@st.cache_resource
def load_all_modules():
    names = [
        ("00_make_dataset.py", "m00"),
        ("01_pool_benchmark.py", "m01"),
        ("02_shared_memory_grades.py", "m02"),
        ("03_manager_review_list.py", "m03"),
        ("04_queue_pipeline.py", "m04"),
        ("05_pipe_control.py", "m05"),
    ]
    loaded = {}
    for filename, mod_name in names:
        spec = importlib.util.spec_from_file_location(mod_name, BASE_DIR / filename)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = mod
        spec.loader.exec_module(mod)
        loaded[mod_name] = mod
    return loaded


@st.cache_data(show_spinner=False)
def cached_load_students(csv_file: str, mtime: float, size: int, quarantine_file: str):
    return m01.load_students(csv_file, quarantine_file)


def count_csv_rows(csv_path: Path) -> int:
    if not csv_path.exists():
        return 0
    with csv_path.open("r", encoding="utf-8") as f:
        return max(0, sum(1 for _ in f) - 1)


def clear_old_outputs(out_dir: Path):
    for name in ("students.csv", "quarantine.csv", "flagged_students.csv", "benchmark_summary.json"):
        p = out_dir / name
        if p.exists():
            p.unlink()


mods = load_all_modules()
m00, m01, m02, m03, m04, m05 = (
    mods["m00"], mods["m01"], mods["m02"], mods["m03"], mods["m04"], mods["m05"]
)

st.session_state.setdefault("logs", [])
st.session_state.setdefault("total_students", 40_000)
st.session_state.setdefault("grade_dist", None)
st.session_state.setdefault("queue_res", None)
st.session_state.setdefault("pipe_msgs", None)
st.session_state.setdefault("run_history", [])

summary_path = DATA_DIR / "benchmark_summary.json"
if "summary" not in st.session_state:
    st.session_state.summary = (
        json.loads(summary_path.read_text(encoding="utf-8"))
        if summary_path.exists()
        else None
    )


def log(msg: str):
    st.session_state.logs.append(msg)
    st.session_state.logs = st.session_state.logs[-60:]


st.title("Parallel Student Grades Processing Dashboard")
csv_path = DATA_DIR / "students.csv"
quarantine_path = DATA_DIR / "quarantine.csv"
flagged_path = DATA_DIR / "flagged_students.csv"
max_workers = max(2, os.cpu_count() or 2)

with st.sidebar.form("controls_form"):
    total_students = st.number_input(
        "Total Students",
        min_value=100,
        max_value=500_000,
        value=int(st.session_state.total_students),
        step=5_000,
    )
    chunk_size = st.selectbox("Chunk Size", [2500, 5000, 10000, 20000, 50000], index=2)
    workers = st.slider("Workers (Pool)", min_value=1, max_value=max_workers, value=min(2, max_workers))
    fresh_start = st.checkbox("Wipe old outputs & logs before run", value=True)

    gen_csv = st.form_submit_button("Generate Fresh CSV Dataset")
    run_01 = st.form_submit_button("01. Speed Benchmark")
    run_02 = st.form_submit_button("02. Shared Memory")
    run_03 = st.form_submit_button("03. Borderline Review")
    run_04 = st.form_submit_button("04. Queue Pipeline")
    run_05 = st.form_submit_button("05. Pipe Control (IPC)")
    run_all = st.form_submit_button("RUN ALL EXPERIMENTS")
    reset_all = st.form_submit_button("Clear All Old Results")

target_students = int(total_students)
st.session_state.total_students = target_students

if reset_all:
    clear_old_outputs(DATA_DIR)
    cached_load_students.clear()
    st.session_state.logs = []
    st.session_state.summary = None
    st.session_state.grade_dist = None
    st.session_state.queue_res = None
    st.session_state.pipe_msgs = None
    st.session_state.run_history = []
    st.rerun()

actions = [gen_csv, run_01, run_02, run_03, run_04, run_05, run_all]
if any(actions):
    if fresh_start and (gen_csv or run_all):
        clear_old_outputs(DATA_DIR)
        cached_load_students.clear()
        st.session_state.logs = []
        st.session_state.summary = None
        st.session_state.grade_dist = None
        st.session_state.queue_res = None
        st.session_state.pipe_msgs = None

    existing_rows = count_csv_rows(csv_path)
    need_generate = gen_csv or (not csv_path.exists()) or (existing_rows != target_students)

    planned = []
    if need_generate:
        planned.append("gen")
    if run_all or run_01:
        planned.append("01")
    if run_all or run_02:
        planned.append("02")
    if run_all or run_03:
        planned.append("03")
    if run_all or run_04:
        planned.append("04")
    if run_all or run_05:
        planned.append("05")

    progress = st.progress(0)
    total_steps = max(1, len(planned))
    done = 0

    with st.status("Running experiments cleanly...", expanded=True) as status:
        if "gen" in planned:
            m00.make_dataset(str(csv_path), total_rows=target_students)
            cached_load_students.clear()
            log(f"[00] Fresh students.csv generated ({target_students} rows)")
            done += 1
            progress.progress(done / total_steps)

        st_stat = csv_path.stat()
        preloaded = cached_load_students(
            str(csv_path), st_stat.st_mtime, st_stat.st_size, str(quarantine_path)
        )

        if "01" in planned:
            summary = m01.run_benchmark(
                str(csv_path),
                chunk_size=int(chunk_size),
                workers=int(workers),
                out_dir=str(DATA_DIR),
                preloaded=preloaded,
                timeout_sec=15,
            )
            st.session_state.summary = summary
            st.session_state.run_history.append({
                "students": summary["total_rows_seen"],
                "workers": summary["workers"],
                "chunk_size": summary["chunk_size"],
                "mode": summary["execution_mode"],
                "seq_sec": summary["seq_sec"],
                "par_sec": summary["par_sec"],
                "speedup": summary["speedup"],
            })
            st.session_state.run_history = st.session_state.run_history[-10:]
            log(
                f"[01] Mode={summary['execution_mode']} | N={summary['total_rows_seen']} | "
                f"W={summary['workers']} | C={summary['chunk_size']} | Speedup={summary['speedup']}x"
            )
            if summary.get("fallback_reason"):
                st.warning(f"Pool fallback used: {summary['fallback_reason']}")
            done += 1
            progress.progress(done / total_steps)

        if "02" in planned:
            res = m02.run_shared_memory(
                csv_path=str(csv_path), workers=int(workers), chunk_size=int(chunk_size)
            )
            st.session_state.grade_dist = res
            log(f"[02] Grades={res['distribution']} | Invariant={res['invariant_ok']}")
            done += 1
            progress.progress(done / total_steps)

        if "03" in planned:
            flagged = m03.run_manager_review(
                out_csv=str(flagged_path),
                csv_path=str(csv_path),
                workers=int(workers),
                chunk_size=int(chunk_size),
            )
            log(f"[03] Flagged borderline={len(flagged)}")
            done += 1
            progress.progress(done / total_steps)

        if "04" in planned:
            res = m04.run_queue_pipeline(csv_path=str(csv_path))
            st.session_state.queue_res = res
            log(f"[04] Queue processed={res['count']} | Mean={res['mean']:.2f}")
            done += 1
            progress.progress(done / total_steps)

        if "05" in planned:
            msgs = m05.run_pipe_control()
            st.session_state.pipe_msgs = msgs
            log(f"[05] Pipe messages={len(msgs)}")
            done += 1
            progress.progress(done / total_steps)

        status.update(label="Completed without stale leftovers!", state="complete")

summary = st.session_state.summary
if summary:
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Students", summary.get("total_rows_seen", target_students))
    c2.metric("Quarantined", summary.get("quarantined_count", 0))
    c3.metric("Sequential (s)", summary.get("seq_sec", 0))
    c4.metric("Parallel (s)", summary.get("par_sec", 0))
    c5.metric("Speedup", f"{summary.get('speedup', 0)}x")

col_left, col_right = st.columns(2)

with col_left:
    st.subheader("Sequential vs Parallel Time")
    if summary:
        fig, ax = plt.subplots(figsize=(5.5, 2.8))
        ax.bar(["Sequential", "Parallel (Pool)"], [summary["seq_sec"], summary["par_sec"]])
        ax.set_ylabel("Seconds")
        st.pyplot(fig)
        plt.close(fig)
    else:
        st.info("Run 01 or RUN ALL to see timing chart.")

with col_right:
    st.subheader("Grade Distribution (02 Shared Memory)")
    grade_res = st.session_state.grade_dist
    if grade_res:
        dist = grade_res["distribution"]
        fig, ax = plt.subplots(figsize=(5.5, 2.8))
        ax.bar(list(dist.keys()), list(dist.values()))
        ax.set_ylabel("Students")
        st.pyplot(fig)
        plt.close(fig)
        st.caption(f"Invariant OK: {grade_res['invariant_ok']} | Valid: {grade_res['valid_total']}")
    else:
        st.info("Run 02 or RUN ALL to see grade distribution.")

if st.session_state.run_history:
    st.subheader("Recent Runs Comparison (No Stale Mix)")
    st.dataframe(st.session_state.run_history, use_container_width=True)

tab_q, tab_f, tab_ipc = st.tabs(["Quarantine (Out-of-Range)", "Borderline Review (48-49.9)", "Queue & Pipe IPC"])

with tab_q:
    if quarantine_path.exists():
        with quarantine_path.open("r", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        st.write(f"Count: {len(rows)}")
        if rows:
            st.dataframe(rows[:50], use_container_width=True)
    else:
        st.caption("No quarantine file yet.")

with tab_f:
    if flagged_path.exists():
        with flagged_path.open("r", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        st.write(f"Count: {len(rows)}")
        if rows:
            st.dataframe(rows[:50], use_container_width=True)
    else:
        st.caption("No flagged file yet.")

with tab_ipc:
    st.write("Queue Pipeline:", st.session_state.queue_res or "Not run yet.")
    st.write("Pipe Control Messages:", st.session_state.pipe_msgs or "Not run yet.")

st.subheader("Execution Logs")
st.code("\n".join(st.session_state.logs[-30:]) or "No logs yet.")
