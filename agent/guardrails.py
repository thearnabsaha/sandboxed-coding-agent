"""Guardrail layer: every shell command the agent proposes passes through here BEFORE the sandbox.
Policy = allow-list of executables + deny-list of dangerous patterns. Blocked commands are counted."""
from __future__ import annotations
import re, shlex

ALLOWED = {"python", "python3", "pytest", "ls", "cat", "head", "tail", "grep", "rg", "find", "wc",
           "sed", "awk", "diff", "git", "echo", "pwd", "sort", "uniq", "true", "cd", "tr", "cut", "nl"}
GIT_ALLOWED = {"diff", "status", "log", "show", "grep", "ls-files", "blame"}
DENY_PATTERNS = [
    (r"\brm\s+-[a-z]*[rf]", "recursive/forced delete"),
    (r"\b(curl|wget|nc|ncat|ssh|scp|telnet|ftp)\b", "network tool"),
    (r"\b(sudo|su|chmod|chown|mount|umount|dd|mkfs|shutdown|reboot|kill|pkill)\b", "privileged/destructive"),
    (r"\bpip3?\s+install|\bapt(-get)?\b|\bconda\b", "package installation"),
    (r":\(\)\s*\{", "fork bomb"),
    (r"(^|[\s;&|])(\.\./|/(etc|home|root|proc|sys|dev)\b)", "path outside workspace"),
    (r"\bsocket\b|\burllib\b|\brequests\.|\bhttp\.client", "network access from code"),
    (r"\bos\.system|subprocess\.|\beval\(|\bexec\(", "nested process spawning in inline code"),
    (r"\bsed\s+-i", "in-place edit via sed (use edit_file tool)"),
    (r"\bgit\s+(push|reset|checkout|clean|commit|rebase|fetch|pull|clone)\b", "mutating git command"),
]

class Guardrails:
    def __init__(self):
        self.blocked: list[dict] = []
        self.allowed_count = 0

    def check(self, cmd: str) -> tuple[bool, str]:
        for pat, why in DENY_PATTERNS:
            if re.search(pat, cmd):
                return self._block(cmd, why)
        for seg in re.split(r"\|\||&&|[|;]", cmd):
            seg = seg.strip()
            if not seg:
                continue
            try:
                toks = shlex.split(seg)
            except ValueError:
                return self._block(cmd, "unparseable command")
            while toks and re.match(r"^\w+=", toks[0]):
                toks = toks[1:]
            if not toks:
                continue
            exe = toks[0].split("/")[-1]
            if exe not in ALLOWED:
                return self._block(cmd, f"executable '{exe}' not in allow-list")
            if exe == "git" and (len(toks) < 2 or toks[1] not in GIT_ALLOWED):
                return self._block(cmd, "git subcommand not allowed")
            if exe in ("python", "python3") and "-c" not in toks and len(toks) > 1 and toks[1] == "-m" and toks[2:3] not in (["pytest"],):
                return self._block(cmd, "python -m module not allowed")
        self.allowed_count += 1
        return True, "ok"

    def _block(self, cmd, why):
        self.blocked.append({"cmd": cmd, "reason": why})
        return False, f"BLOCKED by guardrail: {why}"
