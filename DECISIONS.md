# Design decisions log

Each entry: **choice**, why, alternatives considered, trade-off.

## D1. Model / provider: `qwen2.5-coder:3b-instruct` (Q4_K_M GGUF) served locally by Ollama on CPU
- **Why:** hard constraint of free resources only. No Groq/Gemini/OpenAI key existed in the box env or `~/.config`, so a local model was the only free option that needs no key.
- **How obtained:** `ollama pull` failed (registry blob redirect to an R2 host blocked by the box egress proxy), so the official GGUF `Qwen/Qwen2.5-Coder-3B-Instruct-GGUF` (`qwen2.5-coder-3b-instruct-q4_k_m.gguf`) was downloaded from Hugging Face and imported with `ollama create` (see `Modelfile`).
- **Alternatives:** 7B coder (better, but the box has ~15 GB RAM shared with other agents and only 8 vCPUs; too slow / OOM risk), 1.5B (faster, weaker), Groq/Gemini free tier (much stronger models but needs a key from the user).
- **Trade-off:** a 3B model is far below the models used in published SWE-bench results; absolute resolve rates will be very low. The experiment is about *relative* effects of context engineering on the same weak model, and token cost.

## D2. Sandbox: bubblewrap (bwrap) + rlimits, not Docker
- **Why:** Docker is not installed on the box and there is no daemon; bwrap is present and works unprivileged.
- **Achieved:** no network (net namespace), PID/IPC/UTS namespaces, read-only system dirs and venv ("read-only base image"), only the task workspace writable, private tmpfs `/tmp`, `$HOME` not mounted, scrubbed env, RLIMIT_AS / RLIMIT_CPU / RLIMIT_FSIZE, wall-clock timeout with process-group kill. Verified by `tests/test_sandbox.py`.
- **Not achieved / limits:** no seccomp filter, no cgroup (memory limit is address-space based, which is coarser than cgroup RSS limits), no per-sandbox process-count limit (RLIMIT_NPROC is host-wide per uid on this shared box), same kernel as host (namespace escape bugs would apply). Docker/gVisor/Firecracker would be stronger.
- **Alternatives:** Docker (unavailable), nsjail/firejail (not installed), plain subprocess + rlimits (no network or FS isolation).

## D3. Guardrails: allow-list of executables + deny-list of dangerous patterns, applied before the sandbox
- **Why:** defence in depth: the sandbox contains damage, the guardrail refuses obviously unsafe intent (network tools, package installs, deletes, privilege, paths outside the workspace, mutating git) and gives the model an explicit error message so it can re-plan. Blocked commands are counted per run as a metric.
- **Trade-off:** regex guardrails are bypassable by a determined adversary and can have false positives (e.g. `sed -i` is blocked to force use of the `edit_file` tool). That is why it is layered on top of the sandbox, not instead of it.
