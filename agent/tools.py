"""Tool router: every tool that executes code goes through Guardrails -> Sandbox."""
from __future__ import annotations
import json, os, pathlib, re, shlex
from .guardrails import Guardrails
from .sandbox import Sandbox

TOOL_DOC = """Tools (call exactly one per turn):
- search_code {"pattern": str, "path": str="."}   grep -rnE over *.py (regex, `|` alternation ok); first 60 hits
- read_file  {"path": str, "start": int=1, "end": int=start+199}   show numbered lines (max 300 per call)
- edit_file  {"path": str, "old": str, "new": str}   replace text `old` (must occur exactly once; copy it from read_file WITHOUT the "N: " line prefixes; leading/trailing whitespace differences are tolerated) by `new`
- replace_lines {"path": str, "start": int, "end": int, "new": str}   replace lines start..end (inclusive, numbers from read_file) by `new` (use for larger edits; re-read after editing because numbers shift)
- run_tests  {"path": str}   run pytest on a test file or node id, e.g. sympy/core/tests/test_basic.py::test_x
- run_shell  {"cmd": str}    run an allow-listed command (python -c, grep, ls, cat, git diff, ...) from the repo root; no network, no cd outside the repo
- finish     {"summary": str}   stop when the fix is done (your git diff is the submission)"""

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
                return self._shell(f"grep -rnE --include=*.py {shlex.quote(pat)} {shlex.quote(path)} | head -60")
            if tool == "read_file":
                p = self._safe(args["path"])
                lines = p.read_text().splitlines()
                s = max(1, int(args.get("start", 1) or 1)); e = min(len(lines), int(args.get("end", s + 199) or s + 199), s + 299)
                return f"{args['path']} ({len(lines)} lines)\n" + "\n".join(f"{i}: {lines[i-1]}" for i in range(s, e + 1))
            if tool == "edit_file":
                p = self._safe(args["path"])
                txt = p.read_text(); old = args["old"]; new = args.get("new", "")
                old = re.sub(r"(?m)^\s*\d+: ", "", old) if re.match(r"^\s*\d+: ", old) else old  # strip copied line numbers
                n = txt.count(old)
                if n == 0 and old.strip():  # v2: tolerate leading/trailing whitespace & indentation drift per line
                    pat = r"\n".join(r"[ \t]*" + re.escape(l.strip()) + r"[ \t]*" for l in old.strip("\n").splitlines())
                    ms = list(re.finditer(pat, txt))
                    if len(ms) == 1:
                        m = ms[0]; indent = re.match(r"[ \t]*", m.group(0)).group(0)
                        nl = new.strip("\n").splitlines(); base = re.match(r"[ \t]*", nl[0]).group(0) if nl else ""
                        new2 = "\n".join(indent + l[len(base):] if l.startswith(base) else l for l in nl)
                        p.write_text(txt[:m.start()] + new2 + txt[m.end():])
                        return "edit applied (whitespace-tolerant match).\n" + self._shell("git diff")[:3000]
                    n = len(ms)
                if n != 1:
                    return f"edit failed: `old` text found {n} times (must be exactly 1). Re-read the exact lines, or use replace_lines."
                p.write_text(txt.replace(old, new))
                return "edit applied.\n" + self._shell("git diff")[:3000]
            if tool == "replace_lines":
                p = self._safe(args["path"]); lines = p.read_text().split("\n")
                s_, e_ = int(args["start"]), int(args["end"])
                if not (1 <= s_ <= e_ <= len(lines)):
                    return f"replace_lines failed: range {s_}-{e_} invalid (file has {len(lines)} lines)"
                lines[s_ - 1:e_] = args.get("new", "").rstrip("\n").split("\n") if args.get("new", "") else []
                p.write_text("\n".join(lines))
                return "lines replaced.\n" + self._shell("git diff")[:3000]
            if tool == "run_tests":
                return self._shell(f"pytest -p no:cacheprovider -q -x --tb=short {shlex.quote(args['path'])}")
            if tool == "run_shell":
                return self._shell(args["cmd"])
            return f"unknown tool {tool}"
        except Exception as e:  # noqa
            return f"tool error: {type(e).__name__}: {e}"
