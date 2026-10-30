"""Aggregate raw per-run JSON into results/summary.json, results/per_task.csv and a markdown table."""
import csv, glob, json, pathlib, statistics as st, sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
runs = [json.load(open(f)) for f in sorted(glob.glob(str(ROOT / "results/runs/*.json")))]
rows, summary = [], {}
for r in runs:
    rows.append({"arm": r["arm"], "instance_id": r["instance_id"], "resolved": r["resolved"],
                 "prompt_tokens": r.get("prompt_tokens"), "completion_tokens": r.get("completion_tokens"),
                 "max_prompt_tokens": r.get("max_prompt_tokens"), "llm_calls": r.get("llm_calls"),
                 "wall_s": r.get("wall_s"), "n_blocked": r.get("n_blocked"), "nonempty_patch": bool(r["patch"].strip()),
                 "attempts": len(r.get("attempts", [])), "status": ";".join(a["status"] for a in r.get("attempts", [])),
                 "error": r.get("error"), "served_models": ",".join(r.get("served_models", []))})
with open(ROOT / "results/per_task.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
common = set.intersection(*[{x["instance_id"] for x in rows if x["arm"] == a} for a in "ABC"])
for a in "ABC":
    xs = [x for x in rows if x["arm"] == a and x["instance_id"] in common]
    if not xs: continue
    pt = [x["prompt_tokens"] or 0 for x in xs]
    summary[a] = {"n": len(xs), "resolved": sum(x["resolved"] for x in xs),
                  "resolve_rate": round(sum(x["resolved"] for x in xs) / len(xs), 3),
                  "nonempty_patch": sum(x["nonempty_patch"] for x in xs),
                  "mean_prompt_tokens": round(st.mean(pt)), "sd_prompt_tokens": round(st.pstdev(pt)),
                  "median_prompt_tokens": round(st.median(pt)), "total_prompt_tokens": sum(pt),
                  "mean_completion_tokens": round(st.mean(x["completion_tokens"] or 0 for x in xs)),
                  "mean_peak_prompt_tokens": round(st.mean(x["max_prompt_tokens"] or 0 for x in xs)),
                  "mean_llm_calls": round(st.mean(x["llm_calls"] or 0 for x in xs), 1),
                  "mean_wall_s": round(st.mean(x["wall_s"] or 0 for x in xs), 1),
                  "blocked_total": sum(x["n_blocked"] or 0 for x in xs),
                  "context_overflow_runs": sum("context_overflow" in x["status"] for x in xs),
                  "errors": sum(bool(x["error"]) for x in xs), "cost_usd": 0.0}
(ROOT / "results/summary.json").write_text(json.dumps(summary, indent=1))
names = {"A": "A baseline (full history, no reflection)", "B": "B compaction", "C": "C compaction + reflection"}
print("| Arm | N | Resolved | Resolve rate | Non-empty patch | Mean prompt tok/task (sd) | Total prompt tok | Mean completion tok | Mean peak prompt | Mean LLM calls | Mean wall s | Blocked cmds | Cost |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
for a, s in summary.items():
    print(f"| {names[a]} | {s['n']} | {s['resolved']} | {s['resolve_rate']*100:.0f}% | {s['nonempty_patch']} | {s['mean_prompt_tokens']:,} ({s['sd_prompt_tokens']:,}) | {s['total_prompt_tokens']:,} | {s['mean_completion_tokens']:,} | {s['mean_peak_prompt_tokens']:,} | {s['mean_llm_calls']} | {s['mean_wall_s']} | {s['blocked_total']} | $0 |")
