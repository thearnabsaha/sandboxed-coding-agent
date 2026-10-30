"""Tool router: every tool that executes code goes through Guardrails -> Sandbox."""
from __future__ import annotations
import json, os, pathlib, shlex
from .guardrails import Guardrails
from .sandbox import Sandbox

TOOL_DOC = """Tools (call exactly one per turn):
- search_code {"pattern": str, "path": str="."}   grep -rn for a regex in the repo (first 40 hits)
- read_file  {"path": str, "start": int=1, "end": int=start+79}   show numbered lines
- edit_file  {"path": str, "old": str, "new": str}   replace the exact text `old` (must occur once) by `new`
- run_tests  {"path": str}   run pytest on a test file or test node id, e.g. sympy/core/tests/test_basic.py
- run_shell  {"cmd": str}    run a whitelisted shell command (python, grep, ls, cat, git diff, ...) in the sandbox
- finish     {"summary": str}   stop when the fix is done"""

class ToolRouter:
    def __init__(self, repo: str, python_bin: str, ro_paths: list[str]):
        self.repo = pathlib.Path(repo).resolve()
        self.py = python_bin
        self.guard = Guardrails()
        self.sb = Sandbox(str(self.repo), extra_ro=ro_paths, wall_s=180, cpu_s=180, mem_mb=3072, max_output=12000)

    def _safe(self, rel: str) -> pathlib.Path:
        p = (self.repo / rel.lstrip("/").removeprefix("work/")).resolve()
        if not str(p).startswith(str(self.repo)):
            raise PermissionError("path escapes workspace")
        return p

    def _shell(self, cmd: str) -> str:
        ok, msg = self.guard.check(cmd)
        if not ok:
            return msg
        r = self.sb.run(cmd.replace("python3 ", f"{self.py} ").replace("python ", f"{self.py} ")
                        .replace("pytest ", f"{self.py} -m pytest "))
        return (r.output or "(no output)") + (f"\n[exit {r.returncode}{' TIMEOUT' if r.timed_out else ''}]")

    def call(self, tool: str, args: dict) -> str:
        tool = (tool or "").split(".")[-1]  # e.g. 'repo_browser.search_code' -> 'search_code'
        if tool == "run_shell" and isinstance(args.get("cmd"), list):
            c = args["cmd"]
            args = {"cmd": c[-1] if len(c) >= 3 and c[0] in ("bash", "sh") else " ".join(map(str, c))}
        try:
            if tool == "search_code":
                pat = args.get("pattern", "")
                path = args.get("path", ".") or "."
                return self._shell(f"grep -rnE --include=*.py {shlex.quote(pat)} {shlex.quote(path)} | head -40")
            if tool == "read_file":
                p = self._safe(args["path"])
                lines = p.read_text().splitlines()
                s = max(1, int(args.get("start", 1) or 1)); e = min(len(lines), int(args.get("end", s + 79) or s + 79))
                return f"{args['path']} ({len(lines)} lines)\n" + "\n".join(f"{i}: {lines[i-1]}" for i in range(s, e + 1))
            if tool == "edit_file":
                p = self._safe(args["path"])
                txt = p.read_text(); old = args["old"]
                n = txt.count(old)
                if n != 1:
                    return f"edit failed: `old` text found {n} times (must be exactly 1). Read the file and copy text exactly."
                p.write_text(txt.replace(old, args["new"]))
                return "edit applied.\n" + self._shell("git diff --stat")
            if tool == "run_tests":
                return self._shell(f"pytest -p no:cacheprovider -q -x --tb=short {shlex.quote(args['path'])}")
            if tool == "run_shell":
                return self._shell(args["cmd"])
            return f"unknown tool {tool}"
        except Exception as e:  # noqa
            return f"tool error: {type(e).__name__}: {e}"
