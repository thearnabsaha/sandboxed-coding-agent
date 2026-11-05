"""Agent harness: planner -> ReAct loop (Yao et al. 2022) -> optional Reflexion retry (Shinn et al. 2023)."""
from __future__ import annotations
import json, re, subprocess, time
from .context import ContextManager, Step
from .llm import OllamaLLM
from .tools import ToolRouter, TOOL_DOC

SYSTEM = f"""You are a software engineering agent fixing a GitHub issue in a Python repository (cwd = repo root).
Work step by step: think, then call one tool. Each reply must be a single JSON object:
{{"thought": "<short reasoning>", "tool": "<tool name>", "args": {{...}}}}
{TOOL_DOC}
Workflow (be efficient, the step budget is limited):
1. Locate the relevant code with search_code / read_file (read large chunks, not 20 lines at a time).
2. Optionally reproduce the bug with run_shell: python -c "..." (cwd is already the repo root; never cd).
3. Edit the source with edit_file or replace_lines. Make a minimal fix; do not edit or add tests.
4. Verify: re-run your reproduction and the existing tests of the module you changed with run_tests.
5. Call finish. Your working-tree git diff is your submission, so aim to have an edit by the halfway point."""

def parse_action(text: str):
    """Return the FIRST JSON object containing "tool". v2 fix: models (e.g. Nemotron lightning)
    often emit several JSON actions in one reply; the old greedy regex then failed to parse at all."""
    dec = json.JSONDecoder()
    for m in re.finditer(r"\{", text):
        try:
            d, _ = dec.raw_decode(text, m.start())
        except Exception:
            continue
        if isinstance(d, dict) and "tool" in d:
            return d
    return None

class Agent:
    def __init__(self, llm: OllamaLLM, router: ToolRouter, strategy="full", reflection=False,
                 max_steps=40, max_attempts=2, ctx_limit=64000):
        self.llm, self.router, self.strategy, self.reflection = llm, router, strategy, reflection
        self.max_steps, self.max_attempts, self.ctx_limit = max_steps, (max_attempts if reflection else 1), ctx_limit
        self.trace = []

    def _llm(self, msgs, kind):
        out, rec = self.llm.chat(msgs)
        rec["kind"] = kind
        self.trace.append({"kind": kind, "usage": rec, "output": out[:3000]})
        return out, rec

    def plan(self, task):
        out, _ = self._llm([{"role": "system", "content": "You are a planner for a coding agent."},
                            {"role": "user", "content": task + "\n\nWrite a short numbered plan (max 5 steps) to locate and fix the bug: which symbols to search for, which files are likely involved, how to verify. No code."}], "plan")
        return out.strip()[:1500]

    def attempt(self, task, plan, reflections):
        cm = ContextManager(SYSTEM, task, strategy=self.strategy)
        cm.extra_head.append("Plan:\n" + plan)
        for r in reflections:
            cm.extra_head.append("Reflection from a previous failed attempt (the repo still contains that attempt's edits; see git diff):\n" + r)
        status = "max_steps"
        for i in range(self.max_steps):
            nudge = ""
            if i >= self.max_steps // 2 and not self._has_diff():
                nudge = "You are past half of your step budget and have made NO edit yet. Make your best edit now."
            msgs = cm.build(self.max_steps - i, nudge)
            try:
                out, rec = self._llm(msgs, "act")
            except RuntimeError as e:  # provider failure after retries: end attempt, keep run
                self.trace.append({"kind": "llm_error", "error": str(e)[:500]})
                status = "llm_error"; break
            if rec["prompt_tokens"] >= self.ctx_limit:
                status = "context_overflow"; break
            act = parse_action(out)
            if act is None:
                cm.add_step(Step(i, out[:1500], "invalid", "", "Could not parse a JSON action. Reply with ONE JSON object only: {\"thought\": ..., \"tool\": ..., \"args\": {...}}"))
                continue
            tool, args = str(act.get("tool") or "").split(".")[-1], act.get("args") or {}
            if tool == "finish":
                status = "finished"; break
            obs = self.router.call(tool, args if isinstance(args, dict) else {})
            self.trace.append({"kind": "tool", "tool": tool, "args": args, "obs": obs[:2000]})
            cm.add_step(Step(i, json.dumps(act)[:2000], str(tool), json.dumps(args)[:300], obs))
        return status, len(cm.steps)

    def _has_diff(self):
        return bool(subprocess.run(["git", "diff", "--stat"], cwd=self.router.repo, capture_output=True, text=True).stdout.strip())

    def visible_check(self):
        """Self-verification signal for Reflexion: uses only information available to the agent
        (non-empty diff, package imports, existing tests of the modified modules). Hidden SWE-bench
        tests are NOT used here."""
        diff = subprocess.run(["git", "diff"], cwd=self.router.repo, capture_output=True, text=True).stdout
        if not diff.strip():
            return False, "No source change was made (git diff is empty)."
        files = re.findall(r"^\+\+\+ b/(\S+\.py)", diff, re.M)
        out = self.router._shell("python -c 'import sympy'")
        if "Error" in out:
            return False, "Importing the package fails after your edit:\n" + out[-1500:]
        for f in files:
            parts = f.rsplit("/", 1)
            if len(parts) == 2:
                t = f"{parts[0]}/tests/test_{parts[1]}"
                if (self.router.repo / t).exists():
                    o = self.router._shell(f"pytest -p no:cacheprovider -q -x --tb=short {t}")
                    if "failed" in o or "error" in o.lower().split("[exit")[0][-300:]:
                        return False, f"Existing tests in {t} fail after your edit:\n" + o[-2000:]
        return True, "ok"

    def reflect(self, task, diff, feedback):
        out, _ = self._llm([{"role": "system", "content": "You are reviewing a failed attempt by a coding agent."},
                            {"role": "user", "content": f"{task}\n\nThe attempt produced this diff:\n{diff[:2500] or '(empty)'}\n\nVerification feedback:\n{feedback[:2500]}\n\nIn at most 4 sentences: what went wrong, and what concretely to do differently next attempt."}], "reflect")
        return out.strip()[:1200]

    def run(self, task):
        t0 = time.time()
        plan = self.plan(task)
        reflections, attempts = [], []
        for a in range(self.max_attempts):
            status, nsteps = self.attempt(task, plan, reflections)
            ok, fb = self.visible_check() if self.reflection else (None, "")
            attempts.append({"status": status, "steps": nsteps, "visible_ok": ok, "feedback": fb[:1000]})
            if not self.reflection or ok or a == self.max_attempts - 1:
                break
            diff = subprocess.run(["git", "diff"], cwd=self.router.repo, capture_output=True, text=True).stdout
            reflections.append(self.reflect(task, diff, fb))
        calls = self.llm.calls
        return {"attempts": attempts, "reflections": reflections, "wall_s": round(time.time() - t0, 1),
                "llm_calls": len(calls), "prompt_tokens": sum(c["prompt_tokens"] for c in calls),
                "completion_tokens": sum(c["completion_tokens"] for c in calls),
                "prompt_chars": sum(c["prompt_chars"] for c in calls),
                "max_prompt_tokens": max((c["prompt_tokens"] for c in calls), default=0),
                "blocked_commands": self.router.guard.blocked, "n_blocked": len(self.router.guard.blocked),
                "allowed_commands": self.router.guard.allowed_count}
