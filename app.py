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
