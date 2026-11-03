"""Context engineering.

strategy='full'    : baseline, the whole trajectory verbatim.
strategy='compact' : (1) sliding working context of the last `window` steps verbatim,
                     (2) older steps replaced by rule-based extractive one-line summaries,
                     (3) all raw observations archived in SQLite (MemoryStore) and the top-k most
                         relevant ones re-retrieved each turn (MemGPT tiering, Packer et al. 2023),
                     (4) ordering for 'Lost in the Middle' (Liu et al. 2023): task + instructions first,
                         low-priority summaries/retrieved memory in the middle, most recent steps and a
                         restated task reminder at the very end.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from .memory import MemoryStore

@dataclass
class Step:
    idx: int
    action_text: str
    tool: str
    args: str
    observation: str

def summarize_step(s: Step) -> str:
    obs = s.observation.strip().splitlines()
    first = obs[0][:120] if obs else ""
    return f"- step {s.idx}: {s.tool}({s.args[:100]}) -> {first} [{len(s.observation)} chars, archived]"

@dataclass
class ContextManager:
    system: str
    task: str
    strategy: str = "full"
    window: int = 3
    retrieve_k: int = 2
    obs_limit: int = 8000
    memory: MemoryStore = field(default_factory=MemoryStore)
    steps: list = field(default_factory=list)
    extra_head: list = field(default_factory=list)  # plan, reflections

    def add_step(self, s: Step):
        self.steps.append(s)
        self.memory.add(s.idx, s.tool, s.args, s.observation)

    def _obs(self, text):
        if self.strategy == "compact" and len(text) > self.obs_limit:
            return text[: self.obs_limit // 2] + "\n...[truncated, full text archived in memory]...\n" + text[-self.obs_limit // 2:]
        return text

    def build(self, steps_left: int, nudge: str = "") -> list[dict]:
        head = self.task + ("\n\n" + "\n\n".join(self.extra_head) if self.extra_head else "")
        msgs = [{"role": "system", "content": self.system}, {"role": "user", "content": head}]
        if self.strategy == "full":
            recent, old = self.steps, []
        else:
            recent, old = self.steps[-self.window:], self.steps[:-self.window]
        if old:
            mid = "Summary of earlier steps (older context compacted):\n" + "\n".join(summarize_step(s) for s in old)
            if recent:
                q = " ".join(s.action_text for s in recent[-2:])
                hits = self.memory.search(q, k=self.retrieve_k, exclude_steps={s.idx for s in recent})
                if hits:
                    mid += "\n\nRetrieved from memory (relevant earlier observations):\n" + "\n".join(
                        f"[step {h[0]} {h[1]}({h[2][:80]})]\n{h[3][:800]}" for h in hits)
            msgs.append({"role": "user", "content": mid})
            msgs.append({"role": "assistant", "content": "Understood, continuing."})
        for s in recent:
            msgs.append({"role": "assistant", "content": s.action_text})
            msgs.append({"role": "user", "content": f"Observation (step {s.idx}):\n{self._obs(s.observation)}"})
        if self.strategy == "compact":
            tail = f"Reminder of the task: {self.task[:600]}\n"
        else:
            tail = ""
        tail += (nudge + "\n" if nudge else "") + f"You have {steps_left} steps left. Respond with ONE JSON action."
        msgs.append({"role": "user", "content": tail})
        return msgs
