"""`ui`: compare reviewers on one piece of code in the browser. A small server on 127.0.0.1 only, standard library.

API keys never pass through the page: they stay in .env, and the page only shows which variable is missing. Each review
goes from this computer straight to the chosen provider. Requests from other web sites are refused (`_allowed`), because
a review can cost money.
"""

import json
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import yaml

from reviewbench.config import LOCAL_MODELS, ROOT, load_config
from reviewbench.dataset import read_jsonl
from reviewbench.graph import RIGHT_REASON_DOC
from reviewbench.review import NO_TASK
from reviewbench.reviewers import build_reviewer
from reviewbench.reviewers.base import Prompt
from reviewbench.site import defects

PAGE = Path(__file__).with_name("ui.html")
LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")
MAX_BODY = 1_000_000
PRICES = ("usd_per_mtok_input", "usd_per_mtok_output")
_save_lock = threading.Lock()


def models(cfg: dict) -> list[dict]:
    """Every configured reviewer with its availability. No keys, only the reason one is missing."""
    prompt = Prompt.load("neutral_v1")

    def row(name: str) -> dict:
        try:
            r = build_reviewer(name, cfg, prompt)
            ok, why = r.is_available()
        except KeyError as e:  # a hand-edited entry must not hide the other models
            return {"name": name, "model": "", "ok": False, "why": f"missing or unknown setting: {e.args[0]}"}
        return {"name": name, "model": r.model, "ok": ok, "why": why}

    with ThreadPoolExecutor() as pool:  # some checks wait on a local server or a CLI
        return list(pool.map(row, cfg["reviewers"]))


def examples() -> list[dict]:
    """The real bugs of the published sets, with the known defect, to try the reviewers on."""
    rows = []
    if not (ROOT / RIGHT_REASON_DOC).exists():  # installed with pip: the published data is not in the package
        return rows
    for key, defect in defects((ROOT / RIGHT_REASON_DOC).read_text(encoding="utf-8")).items():
        dataset, sample_id = key.split(":", 1)
        s = next(s for s in read_jsonl(ROOT / "data" / f"{dataset}.jsonl") if s["sample_id"] == sample_id)
        rows.append({"name": f"{s['task_id']} ({s['writer_model']})", "defect": defect, "code": s["code"],
                     "task": s["task_prompt"].strip().strip('"').strip()})
    return rows


def add_model(body: dict) -> None:
    """Save an OpenAI-compatible model to models.local.yaml (git-ignored). ValueError with the reason if refused."""
    name, url, model, env = (str(body.get(k) or "").strip() for k in ("name", "url", "model", "api_key_env"))
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", name):
        raise ValueError("Name: use lower-case letters, digits and hyphens.")
    if name in load_config(local=LOCAL_MODELS)["reviewers"]:
        raise ValueError(f"A model named {name} already exists.")
    parts = urlsplit(url)
    if not parts.hostname or not (parts.scheme == "https" or
                                  parts.scheme == "http" and parts.hostname in LOCAL_HOSTS):
        raise ValueError("URL: use https:// (http:// only for a server on this computer).")
    if not model:
        raise ValueError("Model: enter the model id.")
    if env and not re.fullmatch(r"[A-Z][A-Z0-9_]*", env):
        raise ValueError("Key variable: enter the NAME of the variable in .env, for example OPENAI_API_KEY, not the key.")
    prices = [str(body.get(k) or "").strip().replace(",", ".") for k in PRICES]
    if any(prices) and not all(re.fullmatch(r"\d{1,4}(\.\d+)?", p) for p in prices):
        raise ValueError("Prices: enter both, in USD per 1 million tokens, for example 0.75 and 3.75. Or leave both empty.")
    entry = {"adapter": "openai", "url": url, "model": model} | ({"api_key_env": env} if env else {})
    entry |= {k: float(p) for k, p in zip(PRICES, prices) if p}
    with _save_lock:  # the server answers requests in parallel
        saved = (yaml.safe_load(LOCAL_MODELS.read_text(encoding="utf-8")) if LOCAL_MODELS.exists() else None) or {}
        saved.setdefault("reviewers", {})[name] = entry
        LOCAL_MODELS.parent.mkdir(exist_ok=True)
        LOCAL_MODELS.write_text(yaml.safe_dump(saved, sort_keys=False), encoding="utf-8")


def run_review(body: dict) -> dict:
    name, cfg = str(body.get("model")), load_config(local=LOCAL_MODELS)
    reviewer = build_reviewer(name, cfg, Prompt.load("neutral_v1"))
    rcfg = cfg["reviewers"].get(name, {})
    r = reviewer.review(str(body.get("task") or "").strip() or NO_TASK, body["code"])
    return {"verdict": r.verdict, "line": r.line, "explanation": r.explanation or r.raw_response[:1000],
            "latency_s": r.latency_s, "cost_usd": r.cost_usd,
            # an own model without prices would show as free
            "price_missing": rcfg.get("adapter") == "openai" and "usd_per_mtok_input" not in rcfg}


class Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, body: bytes, kind: str = "application/json") -> None:
        self.send_response(status)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy",
                         "default-src 'self' 'unsafe-inline'; img-src data:; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, data: dict) -> None:
        self._send(status, json.dumps(data).encode("utf-8"))

    def _allowed(self, post: bool = False) -> bool:
        """Only our own page: a local Host (against DNS rebinding), and for POST a JSON body from the same origin."""
        port = self.server.server_port
        hosts = (f"127.0.0.1:{port}", f"localhost:{port}")
        ok = self.headers.get("Host") in hosts
        if post:
            origin = self.headers.get("Origin")
            ok = ok and self.headers.get_content_type() == "application/json" and (
                origin is None or origin in [f"http://{h}" for h in hosts])
        return ok

    def do_GET(self) -> None:
        if not self._allowed():
            return self._json(403, {"error": "refused"})
        if self.path == "/":
            return self._send(200, PAGE.read_bytes(), "text/html")
        if self.path == "/api/state":
            return self._json(200, {"models": models(load_config(local=LOCAL_MODELS)), "examples": examples()})
        self._json(404, {"error": "not found"})

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(min(length, MAX_BODY))
        if not self._allowed(post=True):
            return self._json(403, {"error": "refused"})
        try:
            body = json.loads(raw)
        except ValueError:
            body = None
        if not isinstance(body, dict):
            return self._json(400, {"error": "The request is not a JSON object or is over 1 MB."})
        if self.path == "/api/models":
            try:
                add_model(body)
            except ValueError as e:
                return self._json(400, {"error": str(e)})
            return self._json(200, {"ok": True})
        if self.path == "/api/review":
            if not str(body.get("code") or "").strip():
                return self._json(400, {"error": "Paste some code first."})
            try:
                return self._json(200, run_review(body))
            except Exception as e:  # network, key, quota or CLI failure: shown in that model's card
                return self._json(502, {"error": f"{type(e).__name__}: {e}"[:600]})
        self._json(404, {"error": "not found"})

    def log_message(self, *args) -> None:
        pass


class Server(ThreadingHTTPServer):
    allow_reuse_address = sys.platform != "win32"  # on Windows it would let a second server share the port


def make_server(port: int) -> Server:
    return Server(("127.0.0.1", port), Handler)
