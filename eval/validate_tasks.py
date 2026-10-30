"""Select SWE-bench Lite sympy tasks whose gold patch is verifiable in this environment:
F2P must FAIL at base+test_patch and PASS at base+test_patch+gold patch."""
import json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from eval.swebench import *
out = ROOT / "data/validated_tasks.json"
res = json.loads(out.read_text()) if out.exists() else {}
tasks = [t for t in load_tasks() if t["repo"] == "sympy/sympy" and tuple(map(int, t["version"].split("."))) >= (1, 0)]
for t in tasks:
    iid = t["instance_id"]
    if iid in res: continue
    d = ROOT / "work/validate" / iid
    materialise(t, d)
    apply_patch(d, t["test_patch"])
    f2p = json.loads(t["FAIL_TO_PASS"])
    before, _ = run_tests(d, t, f2p)
    gold_ok = apply_patch(d, t["patch"])
    after, log = run_tests(d, t, f2p)
    ok = bool(after) and len(after) == len(f2p) and all(v == "PASSED" for v in after.values()) and any(v != "PASSED" for v in before.values())
    res[iid] = {"valid": ok, "before": before, "after": after, "gold_applied": gold_ok, "version": t["version"]}
    print(iid, ok, flush=True)
    out.write_text(json.dumps(res, indent=1))
    shutil.rmtree(d)
print(sum(v["valid"] for v in res.values()), "valid of", len(res))
