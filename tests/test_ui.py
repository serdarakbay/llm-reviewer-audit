import json
import threading
import urllib.error
import urllib.request

import pytest
import yaml

from reviewbench import ui
from reviewbench.config import load_config
from reviewbench.reviewers.base import ReviewResult

GOOD = {"name": "my-model", "url": "https://api.example.test/v1", "model": "m1", "api_key_env": "MY_KEY"}


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "LOCAL_MODELS", tmp_path / "models.local.yaml")
    s = ui.make_server(0)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}"
    s.shutdown()
    s.server_close()


def _post(url, body, **headers):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


def test_page_and_state_never_contain_a_key(server, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "TOP-SECRET")
    page = urllib.request.urlopen(server + "/").read().decode()
    state = urllib.request.urlopen(server + "/api/state").read().decode()
    assert "<title>" in page and "TOP-SECRET" not in page + state
    data = json.loads(state)
    assert {"name", "model", "ok", "why"} <= set(data["models"][0])
    assert len(data["examples"]) == 22 and all(x["defect"] and x["code"] for x in data["examples"])


def test_review_returns_the_answer_or_the_error(server, monkeypatch):
    class Fake:
        def review(self, task, code):
            if code == "boom":
                raise RuntimeError("HTTP 401: bad key")
            return ReviewResult("BUG", 1, f"task was {task}", "raw", 0.5, cost_usd=0.01)

    monkeypatch.setattr(ui, "build_reviewer", lambda name, cfg, prompt: Fake())
    status, r = _post(server + "/api/review", {"model": "claude", "task": "T", "code": "x"})
    assert status == 200 and (r["verdict"], r["line"], r["explanation"]) == ("BUG", 1, "task was T")
    status, r = _post(server + "/api/review", {"model": "claude", "task": "T", "code": "boom"})
    assert status == 502 and "401" in r["error"]
    assert _post(server + "/api/review", {"model": "claude", "task": "", "code": " "})[0] == 400


@pytest.mark.parametrize("headers", [{"Origin": "https://evil.test"}, {"Host": "evil.test"},
                                     {"Content-Type": "text/plain"}])
def test_other_sites_cannot_start_paid_calls(server, headers):
    assert _post(server + "/api/review", {"model": "claude", "code": "x"}, **headers)[0] == 403


def test_add_model_saves_the_variable_name_not_a_key(server):
    assert _post(server + "/api/models", GOOD)[0] == 200
    saved = yaml.safe_load(ui.LOCAL_MODELS.read_text(encoding="utf-8"))
    assert saved["reviewers"]["my-model"] == {"adapter": "openai", "url": "https://api.example.test/v1", "model": "m1",
                                              "api_key_env": "MY_KEY"}


@pytest.mark.parametrize("bad", [{"name": "claude"}, {"name": "../x"}, {"url": "http://api.example.test/v1"},
                                 {"api_key_env": "sk-abc123"}, {"model": ""},
                                 {"usd_per_mtok_input": "1"}, {"usd_per_mtok_input": "-1", "usd_per_mtok_output": "2"}])
def test_add_model_refuses_bad_values(server, bad):
    status, r = _post(server + "/api/models", {**GOOD, **bad})
    assert status == 400 and r["error"] and not ui.LOCAL_MODELS.exists()


def test_local_models_are_added_to_the_config_but_never_replace_it(tmp_path):
    local = tmp_path / "models.local.yaml"
    local.write_text(yaml.safe_dump({"reviewers": {"mine": {"model": "m"}, "claude": {"model": "other"}}}))
    r = load_config(local=local)["reviewers"]
    assert r["mine"]["model"] == "m" and r["claude"]["model"] != "other"


def test_a_body_that_is_not_an_object_gets_a_400(server):
    assert _post(server + "/api/review", ["x"])[0] == 400


def test_one_broken_model_entry_does_not_hide_the_others(server):
    ui.LOCAL_MODELS.write_text(yaml.safe_dump({"reviewers": {"broken": {"adapter": "openai", "model": "m"}}}))
    rows = {m["name"]: m for m in json.load(urllib.request.urlopen(server + "/api/state"))["models"]}
    assert not rows["broken"]["ok"] and "url" in rows["broken"]["why"] and "claude" in rows


def test_a_second_server_on_the_same_port_is_refused(server):
    with pytest.raises(OSError):
        ui.make_server(int(server.rsplit(":", 1)[1]))


def test_a_foreign_host_cannot_read_the_page_and_only_this_computer_can_connect(server):
    req = urllib.request.Request(server + "/api/state", headers={"Host": "evil.test"})
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(req)
    assert e.value.code == 403
    s = ui.make_server(0)
    s.server_close()
    assert s.server_address[0] == "127.0.0.1"


def test_models_added_at_the_same_time_are_all_saved(server):
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda i: _post(server + "/api/models", {**GOOD, "name": f"m{i}"})[0], range(8)))
    assert codes == [200] * 8
    assert len(yaml.safe_load(ui.LOCAL_MODELS.read_text(encoding="utf-8"))["reviewers"]) == 8


def test_prices_are_saved_and_a_model_without_them_is_not_shown_as_free(server, monkeypatch):
    priced = {**GOOD, "name": "priced", "usd_per_mtok_input": "0,75", "usd_per_mtok_output": "3.75"}
    assert _post(server + "/api/models", GOOD)[0] == _post(server + "/api/models", priced)[0] == 200
    saved = yaml.safe_load(ui.LOCAL_MODELS.read_text(encoding="utf-8"))["reviewers"]
    assert saved["priced"]["usd_per_mtok_input"] == 0.75 and "usd_per_mtok_input" not in saved["my-model"]

    class Fake:
        def review(self, task, code):
            return ReviewResult("OK", None, "", "raw", 0.5)

    monkeypatch.setattr(ui, "build_reviewer", lambda name, cfg, prompt: Fake())
    missing = {m: _post(server + "/api/review", {"model": m, "code": "x"})[1]["price_missing"]
               for m in ("my-model", "priced", "claude")}
    assert missing == {"my-model": True, "priced": False, "claude": False}
