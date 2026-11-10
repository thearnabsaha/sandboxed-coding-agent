"""v3 task list, rule fixed BEFORE any v3 agent run (DECISIONS.md D13):
all validated sympy SWE-bench-Lite tasks (gold passes F2P, empty fails); sort ids; sample 30 with random.Random(2026).
No size filter (so v3 is harder than v2's <=6-line subset). Gold patch never shown to the agent."""
import json, random, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from eval.swebench import ROOT
val = json.loads((ROOT / "data/validated_tasks.json").read_text())
pool = sorted(i for i, v in val.items() if v.get("valid"))
ids = sorted(random.Random(2026).sample(pool, 30))
(ROOT / "data/v3_task_list.json").write_text(json.dumps({"rule": __doc__.strip(), "pool_size": len(pool), "tasks": ids}, indent=1))
print(len(pool), len(ids))
