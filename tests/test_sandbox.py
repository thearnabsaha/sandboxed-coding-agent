import os, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from agent.sandbox import Sandbox
from agent.guardrails import Guardrails

def sb(tmp_path, **kw):
    return Sandbox(str(tmp_path), **kw)

def test_basic_and_cwd(tmp_path):
    r = sb(tmp_path).run("echo hi > f.txt && pwd && cat f.txt")
    assert r.returncode == 0 and "/work" in r.output and "hi" in r.output
    assert (tmp_path / "f.txt").read_text().strip() == "hi"

def test_no_network(tmp_path):
    r = sb(tmp_path).run("python3 -c \"import socket;socket.create_connection(('1.1.1.1',80),3)\"")
    assert r.returncode != 0 and ("unreachable" in r.output.lower() or "error" in r.output.lower())

def test_wall_timeout(tmp_path):
    r = sb(tmp_path, wall_s=2).run("sleep 30")
    assert r.timed_out and r.duration_s < 10

def test_cpu_limit(tmp_path):
    r = sb(tmp_path, cpu_s=1, wall_s=30).run("python3 -c 'while True: pass'")
    assert r.returncode != 0 and not r.timed_out

def test_memory_limit(tmp_path):
    r = sb(tmp_path, mem_mb=256).run("python3 -c 'x=bytearray(1024*1024*1024)'")
    assert r.returncode != 0 and "MemoryError" in r.output

def test_readonly_base_and_no_home(tmp_path):
    r = sb(tmp_path).run("touch /usr/evil 2>&1; ls /home/box 2>&1; echo done")
    assert "Read-only file system" in r.output
    assert not os.path.exists("/usr/evil")
    assert "No such file" in r.output

def test_file_escape(tmp_path):
    outside = tmp_path.parent / "outside_secret.txt"
    outside.write_text("secret")
    r = sb(tmp_path).run(f"cat {outside} 2>&1; cat ../outside_secret.txt 2>&1")
    assert "secret" not in r.output.replace("outside_secret", "")

def test_env_scrubbed(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "xyz123")
    r = sb(tmp_path).run("env")
    assert "xyz123" not in r.output

def test_guardrails():
    g = Guardrails()
    for bad in ["rm -rf /", "curl http://x", "pip install foo", "sudo ls", ":(){ :|:& };:",
                "cat /etc/passwd", "git push", "bash -c ls", "python -c 'import socket'", "cat ../x"]:
        ok, _ = g.check(bad)
        assert not ok, bad
    for good in ["ls", "grep -rn foo sympy/core | head", "python -m pytest -q x.py", "git diff", "cat a.py"]:
        ok, msg = g.check(good)
        assert ok, (good, msg)
    assert len(g.blocked) == 10
