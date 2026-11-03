"""v2 task subset, rule fixed BEFORE any v2 agent run (see DECISIONS.md D10):
validated sympy tasks (gold passes F2P, empty patch fails) whose gold patch touches exactly ONE file
and changes <= 6 lines (+/-). From those, sample n with random.Random(0). The gold patch is used only
as difficulty metadata for selection; it is never shown to the agent."""
import json, random, re, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from eval.swebench import ROOT, load_tasks

def small_subset(n=20, max_lines=6):
    val = json.loads((ROOT / "data/validated_tasks.json").read_text())
    pool = []
    for t in load_tasks():
        i = t["instance_id"]
        if not val.get(i, {}).get("valid"):
            continue
        files = re.findall(r"^\+\+\+ b/(\S+)", t["patch"], re.M)
        ch = sum(1 for l in t["patch"].splitlines() if l[:1] in "+-" and not l.startswith(("+++", "---")))
        if len(files) == 1 and ch <= max_lines:
            pool.append(i)
    pool.sort()
    return sorted(random.Random(0).sample(pool, min(n, len(pool))))

if __name__ == "__main__":
    print(json.dumps(small_subset(), indent=1))
