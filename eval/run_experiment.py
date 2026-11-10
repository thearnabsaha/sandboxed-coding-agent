"""Run arms A/B/C on the same validated SWE-bench Lite tasks with the same model.
A = full history, no reflection; B = compaction; C = compaction + Reflexion retry."""
import argparse, json, pathlib, subprocess, sys, time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from eval.swebench import ROOT, VENV, load_tasks, materialise, evaluate, python_bin
from agent.llm import OllamaLLM, PollinationsLLM, NvidiaNIMLLM
from agent.tools import ToolRouter
from agent.loop import Agent

ARMS = {"A": dict(strategy="full", reflection=False), "B": dict(strategy="compact", reflection=False),
        "C": dict(strategy="compact", reflection=True)}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arms", default="A,B,C"); ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--max-steps", type=int, default=40); ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--provider", default="pollinations"); ap.add_argument("--model", default="openai"); ap.add_argument("--out", default="results/runs"); ap.add_argument("--reverse", action="store_true"); ap.add_argument("--first-from", default=""); ap.add_argument("--subset", default="v1", choices=["v1","small","v3"])
    a = ap.parse_args()
    val = json.loads((ROOT / "data/validated_tasks.json").read_text())
    import random
    if a.subset == "v3":  # pre-registered list (D13)
        ids = json.loads((ROOT / "data/v3_task_list.json").read_text())["tasks"][: a.n]
    elif a.subset == "small":
        from eval.subset import small_subset
        ids = small_subset(a.n)
    else:
        ids = sorted(random.Random(0).sample(sorted(k for k, v in val.items() if v["valid"]), a.n))
    if a.first_from:  # run tasks already complete in another results dir first (paired comparison)
        done = [i for i in ids if all((ROOT / a.first_from / f"{x}__{i}.json").exists() for x in "ABC")]
        ids = done + [i for i in ids if i not in done]
    if a.reverse:
        ids = ids[::-1]  # second worker walks the list from the other end
    tasks = {t["instance_id"]: t for t in load_tasks()}
    out = ROOT / a.out; out.mkdir(parents=True, exist_ok=True)
    for iid in ids:
        for arm in a.arms.split(","):
            f = out / f"{arm}__{iid}.json"
            if f.exists() or (out / f".lock_{arm}__{iid}").exists():
                continue
            (out / f".lock_{arm}__{iid}").touch()
            t = tasks[iid]
            repo = ROOT / "work/runs" / out.name / f"{arm}__{iid}"
            materialise(t, repo)
            llm = {"pollinations": PollinationsLLM, "nim": NvidiaNIMLLM, "ollama": OllamaLLM}[a.provider](model=a.model, seed=a.seed)
            router = ToolRouter(str(repo), python_bin(), [VENV])
            task = f"Repository: {t['repo']} (cwd is the repo root)\nIssue:\n{t['problem_statement'][:3000]}"
            agent = Agent(llm, router, max_steps=a.max_steps, **ARMS[arm])
            try:
                res = agent.run(task); err = None
            except Exception as e:  # noqa
                res, err = {}, repr(e)
            diff = subprocess.run(["git", "diff"], cwd=repo, capture_output=True, text=True).stdout
            ev = evaluate(repo, t)
            rec = {"instance_id": iid, "arm": arm, "model": a.model, "provider": a.provider, "served_models": sorted({c.get("served_model") or a.model for c in llm.calls}), "seed": a.seed,
                   "max_steps": a.max_steps, **res, "error": err, "patch": diff, "eval": ev,
                   "resolved": ev["resolved"], "cost_usd": 0.0, "trace": agent.trace,
                   "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
            f.write_text(json.dumps(rec, indent=1))
            print(arm, iid, "resolved=", ev["resolved"], "ptok=", res.get("prompt_tokens"), "wall=", res.get("wall_s"), "blocked=", res.get("n_blocked"), flush=True)
            subprocess.run(["rm", "-rf", str(repo)])
            (out / f".lock_{arm}__{iid}").unlink(missing_ok=True)

if __name__ == "__main__":
    main()
