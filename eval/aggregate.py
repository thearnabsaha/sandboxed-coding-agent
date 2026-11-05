"""Aggregate raw per-run JSON into results/summary.json, results/per_task.csv and a markdown table."""
import csv, glob, json, pathlib, statistics as st, sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
import math
RUNDIR = sys.argv[1] if len(sys.argv) > 1 else "results/runs"
TAG = pathlib.Path(RUNDIR).name
runs = [json.load(open(f)) for f in sorted(glob.glob(str(ROOT / RUNDIR / "*.json")))]

def wilson(k, n, z=1.96):
    if n == 0: return (0.0, 0.0)
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(max(0, c - h), 3), round(min(1, c + h), 3))
def mcnemar(b, c):
    """Exact two-sided McNemar (binomial test on discordant pairs)."""
    n = b + c
    if n == 0: return 1.0
    k = min(b, c); p = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return round(min(1.0, 2 * p), 4)
rows, summary = [], {}
for r in runs:
    rows.append({"arm": r["arm"], "instance_id": r["instance_id"], "resolved": r["resolved"],
                 "prompt_tokens": r.get("prompt_tokens"), "completion_tokens": r.get("completion_tokens"),
                 "max_prompt_tokens": r.get("max_prompt_tokens"), "llm_calls": r.get("llm_calls"),
                 "wall_s": r.get("wall_s"), "n_blocked": r.get("n_blocked"), "nonempty_patch": bool(r["patch"].strip()),
                 "attempts": len(r.get("attempts", [])), "status": ";".join(a["status"] for a in r.get("attempts", [])),
                 "error": r.get("error"), "served_models": ",".join(r.get("served_models", []))})
with open(ROOT / f"results/per_task_{TAG}.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
common = set.intersection(*[{x["instance_id"] for x in rows if x["arm"] == a} for a in "ABC"])
summary["all_runs"] = {a: {"n": len(v := [x for x in rows if x["arm"] == a]), "resolved": sum(x["resolved"] for x in v),
    "wilson95": wilson(sum(x["resolved"] for x in v), len(v))} for a in "ABC"}
for a in "ABC":
    xs = [x for x in rows if x["arm"] == a and x["instance_id"] in common]
    if not xs: continue
    pt = [x["prompt_tokens"] or 0 for x in xs]
    summary[a] = {"n": len(xs), "resolved": sum(x["resolved"] for x in xs),
                  "resolve_rate": round(sum(x["resolved"] for x in xs) / len(xs), 3),
                  "resolve_wilson95": wilson(sum(x["resolved"] for x in xs), len(xs)),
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
by = {(x["arm"], x["instance_id"]): x for x in rows}
paired = {}
for a, b in (("A", "B"), ("B", "C"), ("A", "C")):
    ids = sorted(common)
    wins = sum(by[(b, i)]["resolved"] and not by[(a, i)]["resolved"] for i in ids)
    losses = sum(by[(a, i)]["resolved"] and not by[(b, i)]["resolved"] for i in ids)
    ratio = [(by[(b, i)]["prompt_tokens"] or 0) / max(1, by[(a, i)]["prompt_tokens"] or 0) for i in ids]
    import random
    rng = random.Random(0); boots = sorted(st.mean(rng.choices(ratio, k=len(ratio))) for _ in range(2000))
    paired[f"{b}_vs_{a}"] = {"n_pairs": len(ids), f"{b}_only_resolved": wins, f"{a}_only_resolved": losses,
        "mcnemar_exact_p": mcnemar(wins, losses), "mean_prompt_token_ratio": round(st.mean(ratio), 3), "ratio_boot95": (round(boots[49], 3), round(boots[1949], 3))}
summary["paired"] = paired
(ROOT / f"results/summary_{TAG}.json").write_text(json.dumps(summary, indent=1))
names = {"A": "A baseline (full history, no reflection)", "B": "B compaction", "C": "C compaction + reflection"}
print("| Arm | N | Resolved | Resolve rate [Wilson 95%] | Non-empty patch | Mean prompt tok/task (sd) | Total prompt tok | Mean completion tok | Mean peak prompt | Mean LLM calls | Mean wall s | Blocked cmds | Cost |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
for a, s in summary.items():
    if a in ("paired", "all_runs"): continue
    print(f"| {names[a]} | {s['n']} | {s['resolved']} | {s['resolve_rate']*100:.0f}% [{s['resolve_wilson95'][0]*100:.0f}-{s['resolve_wilson95'][1]*100:.0f}%] | {s['nonempty_patch']} | {s['mean_prompt_tokens']:,} ({s['sd_prompt_tokens']:,}) | {s['total_prompt_tokens']:,} | {s['mean_completion_tokens']:,} | {s['mean_peak_prompt_tokens']:,} | {s['mean_llm_calls']} | {s['mean_wall_s']} | {s['blocked_total']} | $0 |")

print()
for k, v in paired.items(): print(k, v)
