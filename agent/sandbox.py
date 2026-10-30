"""Sandboxed command execution.

Docker is NOT installed on the host box, so isolation uses bubblewrap (bwrap),
the unprivileged namespace sandbox used by Flatpak:
  * new network namespace (--unshare-net): no network at all, only a private loopback
  * new PID/IPC/UTS namespaces; process dies with parent
  * read-only bind of system dirs (/usr, /lib, /bin, /etc) and the python venv = "read-only base image"
  * only the per-task workspace is writable; /tmp is a private tmpfs; $HOME is not mounted
  * rlimits via setrlimit in the child: address space, CPU seconds, file size (not NPROC, see _limits)
  * wall-clock timeout via subprocess timeout (kills process group)
  * scrubbed environment (no host env vars / tokens leak in)
"""
from __future__ import annotations
import os, resource, shutil, subprocess, sys, time
from dataclasses import dataclass

RO_DIRS = ["/usr", "/lib", "/lib64", "/bin", "/sbin", "/etc"]

@dataclass
class SandboxResult:
    returncode: int
    output: str
    timed_out: bool
    duration_s: float

class Sandbox:
    def __init__(self, workdir: str, extra_ro: list[str] | None = None, mem_mb: int = 2048,
                 cpu_s: int = 120, wall_s: int = 180, fsize_mb: int = 64, nproc: int = 256,
                 max_output: int = 20000):
        if not shutil.which("bwrap"):
            raise RuntimeError("bubblewrap (bwrap) not found")
        self.workdir = os.path.realpath(workdir)
        self.extra_ro = [os.path.realpath(p) for p in (extra_ro or [])]
        self.mem_mb, self.cpu_s, self.wall_s = mem_mb, cpu_s, wall_s
        self.fsize_mb, self.nproc, self.max_output = fsize_mb, nproc, max_output

    def _argv(self, cmd: str) -> list[str]:
        a = ["bwrap", "--die-with-parent", "--unshare-net", "--unshare-pid", "--unshare-ipc",
             "--unshare-uts", "--new-session", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp"]
        for d in RO_DIRS:
            if os.path.exists(d):
                a += ["--ro-bind", d, d]
        for d in self.extra_ro:
            a += ["--ro-bind", d, d]
        a += ["--bind", self.workdir, "/work", "--chdir", "/work"]
        return a + ["/bin/bash", "-c", cmd]

    def _limits(self):
        mb = 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (self.mem_mb * mb, self.mem_mb * mb))
        resource.setrlimit(resource.RLIMIT_CPU, (self.cpu_s, self.cpu_s))
        resource.setrlimit(resource.RLIMIT_FSIZE, (self.fsize_mb * mb, self.fsize_mb * mb))
        # RLIMIT_NPROC is per *real uid* host-wide (this box runs many processes as the same uid),
        # so it cannot be used as a per-sandbox fork limit; fork bombs are instead caught by the
        # guardrail deny-list + CPU/wall limits + PID namespace teardown.
        os.setsid()

    def run(self, cmd: str, env: dict | None = None) -> SandboxResult:
        clean_env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": "/tmp", "LANG": "C.UTF-8",
                     "PYTHONDONTWRITEBYTECODE": "1"}
        clean_env.update(env or {})
        t0 = time.time()
        p = subprocess.Popen(self._argv(cmd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             env=clean_env, preexec_fn=self._limits)
        timed_out = False
        try:
            out, _ = p.communicate(timeout=self.wall_s)
        except subprocess.TimeoutExpired:
            timed_out = True
            try:
                os.killpg(p.pid, 9)
            except ProcessLookupError:
                pass
            out, _ = p.communicate()
        text = out.decode("utf-8", "replace")
        if len(text) > self.max_output:
            text = text[: self.max_output // 2] + "\n...[truncated]...\n" + text[-self.max_output // 2:]
        return SandboxResult(p.returncode if not timed_out else -9, text, timed_out, time.time() - t0)
