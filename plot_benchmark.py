import json
import matplotlib.pyplot as plt

data = json.loads(open("benchmark_summary.json", encoding="utf-8").read())

labels = ["Sequential", "Parallel (Pool)"]
times = [data["seq_sec"], data["par_sec"]]

plt.figure(figsize=(6, 4))
plt.bar(labels, times)
plt.ylabel("Execution Time (seconds)")
plt.title(f"Speedup: {data['speedup']}x | Quarantined: {data['quarantined_count']}")
plt.tight_layout()
plt.savefig("benchmark_chart.png", dpi=150)
print("Saved benchmark_chart.png")