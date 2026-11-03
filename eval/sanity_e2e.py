"""End-to-end harness sanity check through the SAME code path run_experiment.py uses:
materialise -> (modify working tree) -> `git diff` (what we record as the agent patch) ->
re-apply that recorded diff on a fresh checkout -> evaluate(). Expect gold => resolved, empty => not."""
import json, subprocess, sys, pathlib
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from eval.swebench import ROOT, load_tasks, materialise, apply_patch, evaluate
from eval.subset import small_subset

def check(t, mode):
    a = ROOT / "work/sanity" / f"{mode}_a_{t['instance_id']}"; b = ROOT / "work/sanity" / f"{mode}_b_{t['instance_id']}"
    materialise(t, a)
    if mode == "gold":
        assert apply_patch(a, t["patch"])
    diff = subprocess.run(["git", "diff"], cwd=a, capture_output=True, text=True).stdout
    materialise(t, b)
    if diff:
        assert apply_patch(b, diff)
    ev = evaluate(b, t)
    subprocess.run(["rm", "-rf", str(a), str(b)])
    return t["instance_id"], mode, ev["resolved"]

if __name__ == "__main__":
    ids = set(small_subset(int(sys.argv[1]) if len(sys.argv) > 1 else 20))
    tasks = [t for t in load_tasks() if t["instance_id"] in ids]
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda tm: check(*tm), [(t, m) for t in tasks for m in ("gold", "empty")]))
    ok = all(r == (m == "gold") for _, m, r in res)
    out = {"all_ok": ok, "results": res}
    (ROOT / "results/sanity_e2e_v2.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out))
