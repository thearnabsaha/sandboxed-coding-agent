"""Minimal Ollama chat client with retry/backoff and usage accounting."""
from __future__ import annotations
import json, os, re, time, requests

class OllamaLLM:
    def __init__(self, model=None, host=None, num_ctx=16384, num_predict=512, seed=0, temperature=0.0):
        self.model = model or os.environ.get("MODEL", "qwen2.5-coder-3b-local")
        self.host = host or os.environ.get("OLLAMA_HOST", "http://localhost:11434")
        self.opts = {"num_ctx": num_ctx, "num_predict": num_predict, "seed": seed, "temperature": temperature}
        self.calls = []

    def chat(self, messages, retries=5):
        for i in range(retries):
            try:
                t0 = time.time()
                r = requests.post(f"{self.host}/api/chat", json={"model": self.model, "messages": messages,
                                  "stream": False, "options": self.opts, "keep_alive": "60m"}, timeout=3600)
                r.raise_for_status()
                d = r.json()
                chars = sum(len(m["content"]) for m in messages)
                rec = {"prompt_tokens": d.get("prompt_eval_count", 0), "completion_tokens": d.get("eval_count", 0),
                       "prompt_chars": chars, "latency_s": round(time.time() - t0, 2)}
                self.calls.append(rec)
                return d["message"]["content"], rec
            except Exception as e:  # noqa
                if i == retries - 1:
                    raise
                time.sleep(5 * 2 ** i)


class PollinationsLLM:
    """Free, keyless OpenAI-compatible endpoint (text.pollinations.ai, anonymous tier).
    Alias 'openai' currently serves open-weights gpt-oss-20b; the served model name returned
    in each response is recorded so the exact model can be audited from the logs."""
    def __init__(self, model="openai", url="https://text.pollinations.ai/openai", seed=0, temperature=None, max_tokens=None):
        self.model, self.url, self.seed = model, url, seed
        self.calls = []

    def chat(self, messages, retries=8):
        last = None
        for i in range(retries):
            try:
                t0 = time.time()
                msgs = messages
                if i > 0 and "message header" in str(last):
                    # provider's harmony parser chokes on 'to=<tool>' / '<|...|>' fragments echoed back
                    # from earlier model outputs; strip them and retry
                    msgs = [{"role": m["role"], "content": re.sub(r"<\|[^|]*\|>|\bto=\S+", "", m["content"])} for m in messages]
                body = {"model": self.model, "messages": msgs, "seed": self.seed}
                if i > 0 and "output_token_limit" in str(last):
                    body["reasoning_effort"] = "low"  # gpt-oss ran out of output budget while reasoning
                r = requests.post(self.url, json=body, timeout=300)
                if r.status_code == 400:
                    raise RuntimeError(f"HTTP 400: {r.text[:300]}")
                if r.status_code == 429 or r.status_code >= 500:
                    raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
                r.raise_for_status()
                d = r.json()
                u = d.get("usage") or {}
                msg = d["choices"][0]["message"]
                content = msg.get("content") or ""
                tcs = msg.get("tool_calls") or []
                if not content.strip() and tcs:
                    # gpt-oss sometimes emits native tool calls even when no tools are declared:
                    # normalise them into the harness's JSON action format.
                    fn = tcs[0]["function"]
                    try:
                        args = json.loads(fn.get("arguments") or "{}")
                    except Exception:
                        args = {}
                    content = json.dumps({"thought": (msg.get("reasoning") or "")[:300], "tool": fn["name"], "args": args})
                rec = {"prompt_tokens": u.get("prompt_tokens", 0), "completion_tokens": u.get("completion_tokens", 0),
                       "prompt_chars": sum(len(m["content"]) for m in messages), "latency_s": round(time.time() - t0, 2),
                       "served_model": d.get("model"), "retries": i, "reasoning_effort": body.get("reasoning_effort", "default")}
                self.calls.append(rec)
                return content, rec
            except Exception as e:  # noqa
                last = e
                time.sleep(2 if "output_token_limit" in str(e) else min(120, 5 * 2 ** i))
        raise RuntimeError(f"LLM failed after {retries} retries: {last}")


def global_rate_limit(path="/tmp/nim_rate.lock"):
    """Cross-process limiter (v3): at most one NIM request start per NIM_MIN_INTERVAL seconds across ALL
    workers on the box (default 3.2 s, i.e. <=18.75 req/min incl. retries), via an fcntl-locked timestamp file."""
    import fcntl
    gap = float(os.environ.get("NIM_MIN_INTERVAL", "3.2"))
    with open(path, "a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0); txt = f.read().strip(); last = float(txt) if txt else 0.0
        wait = last + gap - time.time()
        if wait > 0: time.sleep(wait)
        f.seek(0); f.truncate(); f.write(str(time.time())); f.flush()
        fcntl.flock(f, fcntl.LOCK_UN)

class NvidiaNIMLLM:
    """NVIDIA NIM free tier (OpenAI-compatible). Key read from env NVIDIA_API_KEY, never logged."""
    def __init__(self, model="nvidia/nemotron-3-ultra-550b-a55b", url="https://integrate.api.nvidia.com/v1/chat/completions",
                 seed=0, temperature=0.0, max_tokens=1024):
        self.model, self.url = model, url
        # reasoning models spend completion budget on hidden reasoning; give lightning more room
        if "lightning" in model:
            max_tokens = max(max_tokens, 4096)
        elif "ultra" in model:  # v3: probe showed ultra truncating at 1024 completion tokens
            max_tokens = max(max_tokens, 2048)
        self.params = {"seed": seed, "temperature": temperature, "max_tokens": max_tokens}
        self.calls = []
        self._t_last = 0.0

    @staticmethod
    def _clean(messages):
        """Some NIM models (Mistral) reject empty content and consecutive same-role turns: merge/patch."""
        out = []
        for m in messages:
            c = m["content"] if m["content"].strip() else "(empty)"
            if out and out[-1]["role"] == m["role"] and m["role"] != "system":
                out[-1] = {"role": m["role"], "content": out[-1]["content"] + "\n\n" + c}
            else:
                out.append({"role": m["role"], "content": c})
        return out

    def chat(self, messages, retries=8):
        key = os.environ["NVIDIA_API_KEY"]
        last = None
        for i in range(retries):
            try:
                global_rate_limit()
                self._t_last = t0 = time.time()
                r = requests.post(self.url, headers={"Authorization": f"Bearer {key}"},
                                  json={"model": self.model, "messages": self._clean(messages), **self.params}, timeout=300)
                if r.status_code in (429,) or r.status_code >= 500:
                    raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
                if r.status_code >= 400:
                    raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
                d = r.json(); u = d.get("usage") or {}
                msg = d["choices"][0]["message"]
                content = msg.get("content") or ""
                if not content.strip():  # reasoning models may put everything in reasoning_content
                    content = msg.get("reasoning_content") or ""
                rec = {"prompt_tokens": u.get("prompt_tokens", 0), "completion_tokens": u.get("completion_tokens", 0),
                       "prompt_chars": sum(len(m["content"]) for m in messages), "latency_s": round(time.time() - t0, 2),
                       "served_model": d.get("model"), "retries": i}
                self.calls.append(rec)
                import sys as _s; print(f"[nim call {len(self.calls)}] {rec['latency_s']}s ptok={rec['prompt_tokens']} ctok={rec['completion_tokens']}", file=_s.stderr, flush=True)
                return content, rec
            except Exception as e:  # noqa
                last = e
                import sys as _s; print(f"[nim retry {i}] {self.model}: {str(e)[:120]}", file=_s.stderr, flush=True)
                time.sleep(min(120, 5 * 2 ** i))
        raise RuntimeError(f"LLM failed after {retries} retries: {str(last)[:300]}")
