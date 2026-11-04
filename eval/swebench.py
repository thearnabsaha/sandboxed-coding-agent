"""SWE-bench Lite task materialisation + official-style verification (FAIL_TO_PASS / PASS_TO_PASS)
executed inside the bwrap sandbox. Only sympy/sympy tasks are used (pure-Python repo that can be
tested without per-task conda environments); see DECISIONS.md."""
from __future__ import annotations
import json, os, re, shutil, subprocess, sys, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agent.sandbox import Sandbox

CACHE = os.environ.get("SYMPY_CACHE", "/workspace/cache/sympy")
VENV = str(ROOT / ".venv")
PY = "/work/../venv/bin/python"

def load_tasks():
    return [json.loads(l) for l in open(ROOT / "data/swebench_lite.jsonl")]

def materialise(task, dest: pathlib.Path):
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    a = subprocess.run(["git", "-C", CACHE, "archive", task["base_commit"]], stdout=subprocess.PIPE, check=True)
    subprocess.run(["tar", "-x", "-C", str(dest)], input=a.stdout, check=True)
    subprocess.run(["git", "init", "-q"], cwd=dest, check=True)
    subprocess.run(["git", "add", "-A"], cwd=dest, check=True)
    subprocess.run(["git", "-c", "user.email=a@b", "-c", "user.name=a", "commit", "-qm", "base"], cwd=dest, check=True)

def apply_patch(dest, patch: str) -> bool:
    r = subprocess.run(["git", "apply", "--whitespace=nowarn", "-"], cwd=dest, input=patch.encode(), capture_output=True)
    return r.returncode == 0

def sandbox_for(dest, **kw):
    return Sandbox(str(dest), extra_ro=[VENV], **kw)

def python_bin():
    return f"{VENV}/bin/python"

def test_files(test_patch: str):
    return sorted(set(re.findall(r"^\+\+\+ b/(\S+)", test_patch, re.M)))

def _node_ids(dest, task, names):
    files = [f for f in test_files(task["test_patch"]) if f.endswith(".py")]
    ids = []
    for n in names:
        base = n.split("[")[0].strip()
        for f in files:
            p = pathlib.Path(dest) / f
            if p.exists() and re.search(rf"^def {re.escape(base)}\(", p.read_text(), re.M):
                ids.append(f"{f}::{base}")
                break
    return ids

def run_tests(dest, task, names, timeout=600):
    ids = _node_ids(dest, task, names)
    if not ids:
        return {}, "no node ids"
    sb = sandbox_for(dest, wall_s=timeout, cpu_s=timeout, mem_mb=4096, max_output=10**7)
    cmd = f"{python_bin()} -m pytest -p no:cacheprovider -rA -q --tb=no " + " ".join(ids)
    r = sb.run(cmd)
    status = {}
    for line in r.output.splitlines():
        m = re.match(r"^(PASSED|FAILED|ERROR) (\S+)", line)
        if m:
            status[m.group(2).split("::")[-1]] = m.group(1)
    return {i.split("::")[-1]: status.get(i.split("::")[-1], "MISSING") for i in ids}, r.output[-3000:]

def evaluate(dest, task):
    """Apply hidden test_patch onto the agent's modified repo and run F2P + P2P."""
    tp_ok = apply_patch(dest, task["test_patch"])
    f2p = json.loads(task["FAIL_TO_PASS"]); p2p = json.loads(task["PASS_TO_PASS"])
    s1, _ = run_tests(dest, task, f2p)
    s2, _ = run_tests(dest, task, p2p) if p2p else ({}, "")
    f2p_ok = bool(s1) and all(v == "PASSED" for v in s1.values()) and len(s1) == len(f2p)
    p2p_ok_v1 = all(v == "PASSED" for v in s2.values())
    # v2: ignore only P2P tests that also fail WITH THE GOLD PATCH in this env (data/p2p_env_broken.json)
    bf = ROOT / "data/p2p_env_broken.json"
    broken = set(json.loads(bf.read_text()).get(task["instance_id"], {}).get("env_broken_p2p", [])) if bf.exists() else set()
    p2p_failed = [k for k, v in s2.items() if v != "PASSED"]
    p2p_ok = all(k in broken for k in p2p_failed)
    return {"test_patch_applied": tp_ok, "f2p": s1, "p2p_failed": p2p_failed, "p2p_env_broken_ignored": sorted(broken & set(p2p_failed)),
            "resolved_v1_rule": bool(tp_ok and f2p_ok and p2p_ok_v1), "resolved": bool(tp_ok and f2p_ok and p2p_ok)}
