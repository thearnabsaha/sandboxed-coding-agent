import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from agent.context import ContextManager, Step
from agent.memory import MemoryStore

def mk(strategy):
    cm = ContextManager(system="SYS", task="Fix bug in convert_to", strategy=strategy, window=2)
    for i in range(6):
        cm.add_step(Step(i, f"action {i} look at file_{i}", "read_file", f"file_{i}.py", f"content of file_{i} " + "x" * 10000))
    return cm

def test_full_keeps_everything():
    m = mk("full").build(4)
    assert sum("Observation" in x["content"] for x in m) == 6
    assert all("x" * 10000 in x["content"] for x in m if x["content"].startswith("Observation"))

def test_compact_window_summary_and_order():
    m = mk("compact").build(4)
    obs = [x for x in m if x["content"].startswith("Observation")]
    assert len(obs) == 2 and "step 4" in obs[0]["content"] and "step 5" in obs[1]["content"]
    assert "truncated" in obs[0]["content"]
    assert "Summary of earlier steps" in m[2]["content"] and "step 0" in m[2]["content"]
    assert m[0]["content"] == "SYS" and "Fix bug" in m[1]["content"]       # task first
    assert "Reminder of the task" in m[-1]["content"] and "Fix bug" in m[-1]["content"]  # and last

def test_compact_is_smaller():
    full = sum(len(x["content"]) for x in mk("full").build(4))
    comp = sum(len(x["content"]) for x in mk("compact").build(4))
    assert comp < full / 2

def test_memory_retrieval():
    ms = MemoryStore()
    ms.add(0, "read_file", "a.py", "def convert_to(expr): pass")
    ms.add(1, "search_code", "foo", "nothing here")
    hits = ms.search("where is convert_to defined", k=1)
    assert hits and hits[0][0] == 0
    assert ms.search("convert_to", k=1, exclude_steps={0}) == []

def test_parse_action_multiple_objects():
    from agent.loop import parse_action
    t = '{"thought": "a", "tool": "search_code", "args": {"pattern": "x"}}\n{"thought": "b", "tool": "read_file", "args": {}}'
    assert parse_action(t)["tool"] == "search_code"
    assert parse_action('blah {"tool": "finish", "args": {}} trailing }') ["tool"] == "finish"
    assert parse_action("no json") is None

def test_global_rate_limit_spacing(tmp_path, monkeypatch):
    import time
    from agent.llm import global_rate_limit
    monkeypatch.setenv("NIM_MIN_INTERVAL", "0.2")
    t = time.time()
    for _ in range(4): global_rate_limit(str(tmp_path / "l"))
    assert time.time() - t >= 0.6
