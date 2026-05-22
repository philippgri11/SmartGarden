from fastapi.testclient import TestClient
from fastapi import Response

from app import remote_gate


def _client(monkeypatch):
    monkeypatch.setattr(remote_gate.settings, "cloudflare_access_enforce", False)
    return TestClient(remote_gate.app)


def test_remote_gate_allows_read_requests(monkeypatch):
    captured = {}

    async def fake_forward(request, path, body, identity):
        captured["path"] = path
        captured["identity"] = identity
        return Response(content=b'{"ok": true}', media_type="application/json")

    monkeypatch.setattr(remote_gate, "forward_request", fake_forward)
    with _client(monkeypatch) as client:
        response = client.get("/api/runtime")

    assert response.status_code == 200
    assert response.json() == {"ok": True}
    assert captured["path"] == "/api/runtime"
    assert captured["identity"]["email"] == "local-dev"


def test_remote_gate_allows_system_pod_status_read(monkeypatch):
    captured = {}

    async def fake_forward(request, path, body, identity):
        captured["path"] = path
        return Response(content=b'{"available": true, "namespace": "irrigation", "pods": []}', media_type="application/json")

    monkeypatch.setattr(remote_gate, "forward_request", fake_forward)
    with _client(monkeypatch) as client:
        response = client.get("/api/system/pods")

    assert response.status_code == 200
    assert response.json()["available"] is True
    assert captured["path"] == "/api/system/pods"


def test_remote_gate_allows_full_api_control(monkeypatch):
    captured = {}

    async def fake_forward(request, path, body, identity):
        captured["path"] = path
        captured["body"] = body.decode("utf-8")
        return Response(content=b'{"ok": true}', media_type="application/json")

    monkeypatch.setattr(remote_gate, "forward_request", fake_forward)
    with _client(monkeypatch) as client:
        response = client.put(
            "/api/zones/7",
            json={
                "name": "Terrasse",
                "gpio_chip": "/dev/gpiochip1",
                "gpio_line": 23,
                "active": True,
            },
        )

    assert response.status_code == 200
    assert captured["path"] == "/api/zones/7"
    assert '"gpio_chip":"/dev/gpiochip1"' in captured["body"]
    assert '"gpio_line":23' in captured["body"]


def test_remote_gate_allows_run_all(monkeypatch):
    captured = {}

    async def fake_forward(request, path, body, identity):
        captured["path"] = path
        return Response(content=b'{"ok": true}', media_type="application/json")

    monkeypatch.setattr(remote_gate, "forward_request", fake_forward)
    with _client(monkeypatch) as client:
        response = client.post("/api/watering/run-all", json={})

    assert response.status_code == 200
    assert captured["path"] == "/api/watering/run-all"


def test_remote_gate_blocks_non_api_requests(monkeypatch):
    with _client(monkeypatch) as client:
        response = client.get("/help")

    assert response.status_code == 404
    assert response.json()["detail"] == "Only API requests are accepted by the remote gate."


def test_remote_gate_disables_builtin_docs(monkeypatch):
    with _client(monkeypatch) as client:
        response = client.get("/docs")

    assert response.status_code == 404


def test_remote_gate_allows_releasing_safety_stop(monkeypatch):
    captured = {}

    async def fake_forward(request, path, body, identity):
        captured["path"] = path
        return Response(content=b'{"message": "ok"}', media_type="application/json")

    monkeypatch.setattr(remote_gate, "forward_request", fake_forward)
    with _client(monkeypatch) as client:
        response = client.post("/api/system/release-safety-stop", json={})

    assert response.status_code == 200
    assert captured["path"] == "/api/system/release-safety-stop"


def test_remote_gate_requires_access_token_when_enforced(monkeypatch):
    monkeypatch.setattr(remote_gate.settings, "cloudflare_access_enforce", True)
    monkeypatch.setattr(remote_gate.settings, "cloudflare_access_team_domain", "example.cloudflareaccess.com")
    monkeypatch.setattr(remote_gate.settings, "cloudflare_access_audience", "aud-1,aud-2")
    monkeypatch.setattr(remote_gate.settings, "cloudflare_access_service_token_id", None)
    monkeypatch.setattr(remote_gate.settings, "cloudflare_access_service_token_secret", None)
    with TestClient(remote_gate.app) as client:
        response = client.get("/api/runtime")

    assert response.status_code == 401
    assert response.json()["detail"] == "Cloudflare Access token missing."


def test_remote_gate_accepts_forwarded_pages_access_jwt(monkeypatch):
    captured = {}

    def fake_verify(request):
        assert request.headers["X-SmartGarden-Access-Jwt"] == "ui-jwt"
        return {"email": "user@example.org"}

    async def fake_forward(request, path, body, identity):
        captured["identity"] = identity
        captured["forwarded_headers"] = dict(request.headers)
        return Response(content=b'{"ok": true}', media_type="application/json")

    monkeypatch.setattr(remote_gate.settings, "cloudflare_access_enforce", True)
    monkeypatch.setattr(remote_gate, "verify_cloudflare_access", fake_verify)
    monkeypatch.setattr(remote_gate, "forward_request", fake_forward)
    with TestClient(remote_gate.app) as client:
        response = client.get("/api/runtime", headers={"X-SmartGarden-Access-Jwt": "ui-jwt"})

    assert response.status_code == 200
    assert captured["identity"]["email"] == "user@example.org"


def test_remote_gate_rejects_spoofed_service_token_id_without_secret(monkeypatch):
    monkeypatch.setattr(remote_gate.settings, "cloudflare_access_enforce", True)
    monkeypatch.setattr(remote_gate.settings, "cloudflare_access_team_domain", "example.cloudflareaccess.com")
    monkeypatch.setattr(remote_gate.settings, "cloudflare_access_audience", "aud-1")
    monkeypatch.setattr(remote_gate.settings, "cloudflare_access_service_token_id", "pages-token.access")
    monkeypatch.setattr(remote_gate.settings, "cloudflare_access_service_token_secret", "service-secret")

    with TestClient(remote_gate.app) as client:
        response = client.get("/api/runtime", headers={"Cf-Access-Client-Id": "pages-token.access"})

    assert response.status_code == 401
    assert response.json()["detail"] == "Cloudflare Access service token invalid."


def test_remote_gate_accepts_pages_proxy_header_after_cloudflare_access(monkeypatch):
    captured = {}

    async def fake_forward(request, path, body, identity):
        captured["identity"] = identity
        captured["forwarded_headers"] = dict(request.headers)
        return Response(content=b'{"ok": true}', media_type="application/json")

    monkeypatch.setattr(remote_gate.settings, "cloudflare_access_enforce", True)
    monkeypatch.setattr(remote_gate.settings, "cloudflare_access_team_domain", "example.cloudflareaccess.com")
    monkeypatch.setattr(remote_gate.settings, "cloudflare_access_audience", "aud-1")
    monkeypatch.setattr(remote_gate.settings, "cloudflare_access_service_token_id", "pages-token.access")
    monkeypatch.setattr(remote_gate.settings, "cloudflare_access_service_token_secret", "service-secret")
    monkeypatch.setattr(remote_gate, "forward_request", fake_forward)

    with TestClient(remote_gate.app) as client:
        response = client.get("/api/runtime", headers={"X-SmartGarden-Pages-Proxy-Id": "pages-token.access"})

    assert response.status_code == 200
    assert captured["identity"]["email"] == "cloudflare-pages-proxy"


def test_remote_gate_accepts_configured_access_service_token_pair(monkeypatch):
    captured = {}

    async def fake_forward(request, path, body, identity):
        captured["identity"] = identity
        return Response(content=b'{"ok": true}', media_type="application/json")

    monkeypatch.setattr(remote_gate.settings, "cloudflare_access_enforce", True)
    monkeypatch.setattr(remote_gate.settings, "cloudflare_access_team_domain", "example.cloudflareaccess.com")
    monkeypatch.setattr(remote_gate.settings, "cloudflare_access_audience", "aud-1")
    monkeypatch.setattr(remote_gate.settings, "cloudflare_access_service_token_id", "pages-token.access")
    monkeypatch.setattr(remote_gate.settings, "cloudflare_access_service_token_secret", "service-secret")
    monkeypatch.setattr(remote_gate, "forward_request", fake_forward)

    with TestClient(remote_gate.app) as client:
        response = client.get(
            "/api/runtime",
            headers={
                "Cf-Access-Client-Id": "pages-token.access",
                "Cf-Access-Client-Secret": "service-secret",
            },
        )

    assert response.status_code == 200
    assert captured["identity"]["email"] == "cloudflare-pages-proxy"
