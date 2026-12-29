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
def cached_load_students(csv_file: str, mtime: float, quarantine_file: str):
    return m01.load_students(csv_file, quarantine_file)


mods = load_all_modules()
m00, m01, m02, m03, m04, m05 = (
    mods["m00"], mods["m01"], mods["m02"], mods["m03"], mods["m04"], mods["m05"]
)

st.session_state.setdefault("logs", [])
st.session_state.setdefault("total_students", 40_000)

summary_path = DATA_DIR / "benchmark_summary.json"
if "summary" not in st.session_state:
    st.session_state.summary = (
        json.loads(summary_path.read_text(encoding="utf-8"))
        if summary_path.exists()
        else None
    )


def log(msg):
    st.session_state.logs.append(msg)


st.title("Parallel Student Grades Processing Dashboard")
csv_path = DATA_DIR / "students.csv"
quarantine_path = DATA_DIR / "quarantine.csv"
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

    gen_csv = st.form_submit_button("Load / Generate CSV Dataset")
    run_01 = st.form_submit_button("01. Speed Benchmark")
    run_02 = st.form_submit_button("02. Shared Memory")
    run_03 = st.form_submit_button("03. Borderline Review")
    run_04 = st.form_submit_button("04. Queue Pipeline")
    run_05 = st.form_submit_button("05. Pipe Control (IPC)")
    run_all = st.form_submit_button("RUN ALL EXPERIMENTS")

st.session_state.total_students = int(total_students)

actions = [gen_csv, run_01, run_02, run_03, run_04, run_05, run_all]
if any(actions):
    with st.status("Running experiments...", expanded=True) as status:
        progress = st.progress(0)
        steps_done = 0
        total_steps = (
            (1 if (gen_csv or run_all or (run_01 and not csv_path.exists())) else 0)
            + (1 if (run_all or run_01) else 0)
            + (1 if (run_all or run_02) else 0)
            + (1 if (run_all or run_03) else 0)
            + (1 if (run_all or run_04) else 0)
            + (1 if (run_all or run_05) else 0)
        ) or 1

        def advance():
            global steps_done
            steps_done += 1
            progress.progress(min(1.0, steps_done / total_steps))

        if gen_csv or (run_all and not csv_path.exists()) or (run_01 and not csv_path.exists()):
            m00.make_dataset(str(csv_path), total_rows=int(total_students))
            cached_load_students.clear()
            log(f"[00] Generated students.csv with {int(total_students)} rows")
            advance()

        preloaded = None
        if csv_path.exists() and (run_all or run_01):
            preloaded = cached_load_students(
                str(csv_path), csv_path.stat().st_mtime, str(quarantine_path)
            )

        if run_all or run_01:
            summary = m01.run_benchmark(
                str(csv_path),
                chunk_size=int(chunk_size),
                workers=int(workers),
                out_dir=str(DATA_DIR),
                preloaded=preloaded,
            )
            st.session_state.summary = summary
            log(
                f"[01] N={summary['total_rows_seen']} | Seq={summary['seq_sec']}s | "
                f"Par={summary['par_sec']}s | Speedup={summary['speedup']}x"
            )
            advance()

        if run_all or run_02:
            res = m02.run_shared_memory(
                csv_path=str(csv_path), workers=int(workers), chunk_size=int(chunk_size)
            )
            log(f"[02] Grades={res['distribution']} | Invariant={res['invariant_ok']}")
            advance()

        if run_all or run_03:
            flagged = m03.run_manager_review(
                out_csv=str(DATA_DIR / "flagged_students.csv"),
                csv_path=str(csv_path),
                workers=int(workers),
                chunk_size=int(chunk_size),
            )
            log(f"[03] Flagged count={len(flagged)}")
            advance()

        if run_all or run_04:
            res = m04.run_queue_pipeline(csv_path=str(csv_path))
            log(f"[04] Processed={res['count']} | Mean={res['mean']:.2f}")
            advance()

        if run_all or run_05:
            msgs = m05.run_pipe_control()
            log(f"[05] Pipe messages={len(msgs)}")
            advance()

        status.update(label="Done!", state="complete")

summary = st.session_state.summary
if summary:
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Students", summary.get("total_rows_seen", st.session_state.total_students))
    c2.metric("Quarantined", summary.get("quarantined_count", 0))
    c3.metric("Sequential (s)", summary.get("seq_sec", 0))
    c4.metric("Parallel (s)", summary.get("par_sec", 0))

    fig, ax = plt.subplots(figsize=(6, 3))
    ax.bar(["Sequential", "Parallel (Pool)"], [summary["seq_sec"], summary["par_sec"]])
    st.pyplot(fig)
    plt.close(fig)

st.code("\n".join(st.session_state.logs[-30:]) or "No logs yet.")