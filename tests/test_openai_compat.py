import io
import json
import urllib.error

import pytest

from reviewbench.reviewers import build_reviewer
from reviewbench.reviewers import openai_compat as mod
from reviewbench.reviewers.base import Prompt
from reviewbench.runner import is_retryable

CFG = {"reviewers": {"mine": {"adapter": "openai", "url": "https://api.example.test/v1/", "model": "m1",
                              "api_key_env": "MINE_KEY", "usd_per_mtok_input": 1.0, "usd_per_mtok_output": 2.0}}}


def _reviewer(**extra):
    return build_reviewer("mine", {"reviewers": {"mine": dict(CFG["reviewers"]["mine"], **extra)}},
                          Prompt.load("neutral_v1"))


def test_review_sends_the_prompt_and_reads_verdict_tokens_and_cost(monkeypatch):
    monkeypatch.setenv("MINE_KEY", "secret")
    sent = {}

    def fake(req, timeout):
        sent.update(url=req.full_url, auth=req.get_header("Authorization"), body=json.loads(req.data))
        return io.BytesIO(json.dumps({
            "choices": [{"message": {"content": '{"verdict": "BUG", "line": 2, "explanation": "x"}'}}],
            "usage": {"prompt_tokens": 1000, "completion_tokens": 500}}).encode())

    monkeypatch.setattr(mod, "_open", fake)
    r = _reviewer().review("TASK", "def f():\n    return 1\n")
    assert sent["url"] == "https://api.example.test/v1/chat/completions" and sent["auth"] == "Bearer secret"
    assert sent["body"]["model"] == "m1" and sent["body"]["temperature"] == 0
    assert "TASK" in sent["body"]["messages"][-1]["content"]
    assert (r.verdict, r.line, r.input_tokens, r.output_tokens, r.cost_usd) == ("BUG", 2, 1000, 500, 0.002)


def test_missing_key_is_reported_and_a_local_server_needs_none(monkeypatch):
    monkeypatch.delenv("MINE_KEY", raising=False)
    ok, why = _reviewer().is_available()
    assert not ok and "MINE_KEY" in why
    assert _reviewer(api_key_env=None).is_available() == (True, "")


@pytest.mark.parametrize("status, retry", [(429, True), (503, True), (401, False), (400, False)])
def test_http_errors_say_why_and_only_temporary_ones_are_retried(monkeypatch, status, retry):
    monkeypatch.setenv("MINE_KEY", "secret")

    def fail(req, timeout):
        raise urllib.error.HTTPError(req.full_url, status, "no", {}, io.BytesIO(b'{"error": "the reason"}'))

    monkeypatch.setattr(mod, "_open", fail)
    with pytest.raises(RuntimeError, match="the reason") as e:
        _reviewer().review("T", "x = 1\n")
    assert is_retryable(e.value) is retry and "secret" not in str(e.value)


def test_redirects_are_refused_so_the_key_stays_with_the_configured_host():
    assert mod._NoRedirect().redirect_request(None, None, 302, "", {}, "https://other.test") is None


def test_a_key_with_a_line_end_works_and_never_shows_up_in_an_error(monkeypatch):
    monkeypatch.setenv("MINE_KEY", "sk-secret\r\n")
    seen = []
    monkeypatch.setattr(mod, "_open", lambda req, timeout: seen.append(req.get_header("Authorization")) or io.BytesIO(
        b'{"error": {"message": "model is loading"}}'))
    with pytest.raises(RuntimeError, match="model is loading"):  # HTTP 200 with an error body: show the reason
        _reviewer().review("T", "x = 1\n")
    assert seen == ["Bearer sk-secret"]
    monkeypatch.setenv("MINE_KEY", " \n")
    assert not _reviewer().is_available()[0]


def test_a_real_redirect_does_not_send_the_key_on(monkeypatch):
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    seen = []

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(302)
            self.send_header("Location", "/elsewhere")
            self.end_headers()

        def do_GET(self):
            seen.append(self.path)
            self.send_response(200)
            self.end_headers()

        def log_message(self, *a):
            pass

    s = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    monkeypatch.setenv("MINE_KEY", "secret")
    try:
        with pytest.raises(RuntimeError, match="HTTP 302"):
            _reviewer(url=f"http://127.0.0.1:{s.server_port}/v1").review("T", "x = 1\n")
    finally:
        s.shutdown()
        s.server_close()
    assert seen == []
