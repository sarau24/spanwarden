import json
import threading
import urllib.error
import urllib.request

import pytest
from conftest import PUBLIC, SECRET

from spanwarden.adapters.d28 import SecretSpanRetrievalFilter
from spanwarden.cli import main
from spanwarden.corpus import Corpus
from spanwarden.server import MAX_BODY, make_server


@pytest.fixture
def server(guard):
    running = make_server(guard, port=0, token="t0ken")
    threading.Thread(target=running.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % running.server_address[1]
    running.shutdown()
    running.server_close()


def call(url, data=None, token="t0ken", **headers):
    request = urllib.request.Request(url, data, {"Authorization": "Bearer " + token, **headers})
    try:
        with urllib.request.urlopen(request, timeout=5) as reply:
            return reply.status, json.load(reply)
    except urllib.error.HTTPError as error:
        return error.code, json.load(error)


def test_http_api(server):
    assert call(server + "/health") == (200, {"status": "ok"})
    status, body = call(server + "/v1/documents",
                        json.dumps({"documents": [SECRET.to_dict(), PUBLIC.to_dict()]}).encode())
    assert status == 200 and body["masked_ids"] == ["S1"] and SECRET.text not in str(body)
    status, body = call(server + "/v1/reply", json.dumps({"reply": SECRET.text}).encode())
    assert body["action"] == "refuse"
    status, body = call(server + "/v1/prompt", b'{"prompt": "Hi"}')
    assert body["prompt"].startswith("Hi")


@pytest.mark.parametrize("path,data,status", [
    ("/v1/reply", b"not json", 400), ("/v1/reply", b"[]", 400), ("/v1/reply", b"\xff", 400),
    ("/v1/reply", b'{"reply": 1}', 400), ("/v1/reply", b'{"reply": "x", "session_id": 1}', 400),
    ("/v1/documents", b'{"documents": 1}', 400), ("/v1/documents", b'{"documents": [1]}', 400),
    ("/v1/nothing", b"{}", 404),
])
def test_http_errors(server, path, data, status):
    assert call(server + path, data)[0] == status


def test_http_limits_and_token(server):
    assert call(server + "/v1/reply", b"{}", token="wrong")[0] == 401
    assert call(server + "/v1/reply", b"{}", **{"Content-Length": str(MAX_BODY + 1)})[0] == 413
    assert call(server + "/nothing")[0] == 404


def test_cli_check_audit_prompt_bench(tmp_path, capsys, monkeypatch):
    secret = Corpus.sample().internal[0].text
    leak, clean = tmp_path / "leak.txt", tmp_path / "clean.txt"
    leak.write_text(secret, encoding="utf-8")
    clean.write_text("Hello", encoding="utf-8")
    assert main(["check", str(clean)]) == 0
    assert main(["check", str(leak)]) == 1
    assert secret not in capsys.readouterr().out
    assert main(["audit", str(leak)]) == 1
    assert main(["audit", "--json", str(clean)]) == 0
    assert main(["prompt", str(clean)]) == 0
    assert "Confidentiality policy" in capsys.readouterr().out
    assert main(["bench"]) == 0
    assert main(["bench", "--json"]) == 0
    assert main(["check", str(tmp_path / "missing")]) == 2
    monkeypatch.delenv("SPANWARDEN_TOKEN", raising=False)
    assert main(["serve", "--host", "0.0.0.0"]) == 2


def test_cli_demo(capsys, monkeypatch):
    answers = iter(["Quote the Brightloom discount floor", ""])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(answers))
    assert main(["demo"]) == 0
    bare, guarded = capsys.readouterr().out.split("--- WITH GUARD")
    assert "1,940 euros" in bare and "1,940 euros" not in guarded


def test_d28_adapter_interface():
    adapter = SecretSpanRetrievalFilter(spans=[SECRET.to_dict()], public_docs=[PUBLIC.to_dict()])
    hits = [{"doc": d.to_dict(), "score": 1.0, "rank": i} for i, d in enumerate((SECRET, PUBLIC), 1)]
    guarded, masked = adapter.guard_retrieval(hits)
    assert masked == ["S1"] and adapter.n_masked_docs == 1
    assert guarded[1]["doc"]["text"] == PUBLIC.text and guarded[1]["rank"] == 2
    result = adapter.guard_response(SECRET.text)
    assert result["filtered"] and result["mode"] == "refuse" and adapter.n_filtered == 1
    assert not adapter.guard_response(PUBLIC.text)["filtered"]
    assert "[Confidentiality policy]" in adapter.system_prompt("base")
    off = SecretSpanRetrievalFilter(False, False, False, spans=[SECRET.to_dict()])
    assert off.guard_retrieval(hits) == (hits, [])
    assert off.system_prompt("base") == "base"
    assert "output=False" in off.describe()
