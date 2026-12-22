"""Reviewer for any server with an OpenAI-compatible /chat/completions endpoint (hosted or local, e.g. LM Studio, vLLM).

Config: adapter: openai, url (up to /v1), model, api_key_env (the NAME of the .env variable; leave out for a local
server without a key), optional usd_per_mtok_input / usd_per_mtok_output, temperature (null = do not send it),
timeout_s, concurrency, max_cost_usd.
"""

import json
import os
import time
import urllib.error
import urllib.request

from reviewbench.reviewers.base import Prompt, ReviewResult, parse_review


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would carry the Authorization header to another host."""

    def redirect_request(self, *args, **kwargs):
        return None


def _open(req, timeout):
    return urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout)


class OpenAICompatReviewer:
    name = "openai"

    def __init__(self, cfg: dict, prompt: Prompt):
        self.model = cfg["model"]
        self.url = cfg["url"].rstrip("/")
        self.api_key_env = cfg.get("api_key_env")
        self.temperature = cfg.get("temperature", 0)
        self.price_in = cfg.get("usd_per_mtok_input", 0.0)
        self.price_out = cfg.get("usd_per_mtok_output", 0.0)
        self.timeout_s = cfg.get("timeout_s", 300)
        self.prompt = prompt
        self.concurrency = int(cfg.get("concurrency", 1))
        self.max_cost_usd = cfg.get("max_cost_usd")

    def _key(self) -> str:
        """Without the line end a copied key can carry: http.client would print the whole key in its error."""
        return os.environ.get(self.api_key_env, "").strip()

    def is_available(self) -> tuple[bool, str]:
        if self.api_key_env and not self._key():
            return False, f"{self.api_key_env} is not set (add it to .env)"
        return True, ""

    def review(self, task_prompt: str, code: str, context: str = "") -> ReviewResult:
        messages = [{"role": "system", "content": self.prompt.system}] if self.prompt.system else []
        messages.append({"role": "user", "content": self.prompt.render(task_prompt, code, context)})
        body = {"model": self.model, "messages": messages}
        if self.temperature is not None:
            body["temperature"] = self.temperature
        headers = {"Content-Type": "application/json", "User-Agent": "review-bench"}
        if self.api_key_env:
            headers["Authorization"] = f"Bearer {self._key()}"
        req = urllib.request.Request(f"{self.url}/chat/completions", json.dumps(body).encode("utf-8"), headers)
        start = time.perf_counter()
        try:
            with _open(req, self.timeout_s) as r:
                data = json.load(r)
        except urllib.error.HTTPError as e:  # as text: the runner retries 429/5xx, not a wrong key or model name
            raise RuntimeError(f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:500]}") from None
        latency = time.perf_counter() - start

        if not data.get("choices"):  # some servers answer 200 with an error body
            raise RuntimeError(f"no answer from the server: {str(data)[:500]}")
        raw = data["choices"][0]["message"].get("content") or ""
        usage = data.get("usage") or {}
        tokens_in, tokens_out = usage.get("prompt_tokens") or 0, usage.get("completion_tokens") or 0
        verdict, line, explanation = parse_review(raw)
        return ReviewResult(
            verdict=verdict, line=line, explanation=explanation, raw_response=raw, latency_s=latency,
            input_tokens=tokens_in, output_tokens=tokens_out,
            cost_usd=(tokens_in * self.price_in + tokens_out * self.price_out) / 1e6)
