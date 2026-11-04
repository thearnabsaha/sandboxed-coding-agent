"""Harness fix (v2): SWE-bench PASS_TO_PASS lists were recorded in the original (older Python) envs.
Under our Python 3.13 env some P2P tests fail EVEN WITH THE GOLD PATCH (env drift), which made those
tasks unresolvable by any agent. v1 validation only checked FAIL_TO_PASS. Here we record, per task,
the P2P tests that fail with the gold patch; evaluate() excludes exactly those (and nothing else)."""
import json, sys, pathlib
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from eval.swebench import ROOT, load_tasks, materialise, apply_patch, run_tests

def one(t):
    d = ROOT / "work/p2p" / t["instance_id"]; materialise(t, d)
    apply_patch(d, t["patch"]); apply_patch(d, t["test_patch"])
    p2p = json.loads(t["PASS_TO_PASS"])
    s, _ = run_tests(d, t, p2p) if p2p else ({}, "")
    import shutil; shutil.rmtree(d, ignore_errors=True)
    return t["instance_id"], sorted(k for k in p2p if s.get(k) != "PASSED"), len(p2p)

if __name__ == "__main__":
    val = json.loads((ROOT / "data/validated_tasks.json").read_text())
    tasks = [t for t in load_tasks() if val.get(t["instance_id"], {}).get("valid")]
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(one, tasks))
    out = {i: {"env_broken_p2p": b, "n_p2p": n} for i, b, n in res}
    (ROOT / "data/p2p_env_broken.json").write_text(json.dumps(out, indent=1))
    print(sum(1 for v in out.values() if v["env_broken_p2p"]), "of", len(out), "tasks have env-broken P2P tests")
