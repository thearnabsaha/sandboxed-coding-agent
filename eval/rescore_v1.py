"""Re-evaluate recorded v1 patches with the v2 evaluator (env-broken P2P excluded). Agent behaviour unchanged."""
import json, glob, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from eval.swebench import ROOT, load_tasks, materialise, apply_patch, evaluate
T = {t["instance_id"]: t for t in load_tasks()}
out = {}
for f in sorted(glob.glob(str(ROOT / "results/runs*/*.json"))):
    if "v2" in f: continue
    d = json.load(open(f)); key = f.split("results/")[1]
    if not d["patch"].strip():
        out[key] = {"resolved_v2_eval": False, "empty_patch": True}; continue
    w = ROOT / "work/rescore" / pathlib.Path(f).stem; materialise(T[d["instance_id"]], w)
    ok = apply_patch(w, d["patch"]); ev = evaluate(w, T[d["instance_id"]]) if ok else {"resolved": False}
    out[key] = {"resolved_v2_eval": ev["resolved"], "empty_patch": False, "patch_applied": ok}
(ROOT / "results/v1_rescored_v2_eval.json").write_text(json.dumps(out, indent=1))
print(sum(v["resolved_v2_eval"] for v in out.values()), "resolved of", len(out), "; non-empty patches:", sum(not v["empty_patch"] for v in out.values()))
