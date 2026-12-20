import pytest
from fastapi.testclient import TestClient

from backend import api


@pytest.fixture
def app_client(monkeypatch, tmp_path):
    monkeypatch.setenv("SESSION_SECRET", "s" * 40)
    monkeypatch.setenv("ADMIN_PASSWORD_HASH", api.hash_password("correct horse battery"))
    monkeypatch.setenv("BIS_DB_PATH", str(tmp_path / "t.sqlite3"))
    monkeypatch.setenv("COOKIE_SECURE", "0")
    api.limiter.hits.clear()
    return TestClient(api.app)


def test_password_hashing_roundtrip():
    h = api.hash_password("a long admin password")
    assert h.startswith("pbkdf2_sha256$100000$")
    assert api.verify_password("a long admin password", h)
    assert not api.verify_password("wrong", h)
    with pytest.raises(ValueError):
        api.hash_password("short")


def test_auth_required(app_client):
    assert app_client.get("/api/websites").status_code == 401
    assert app_client.get("/api/health").json() == {"ok": True}


def test_login_and_access(app_client):
    assert app_client.post("/api/login", json={"password": "nope"}).status_code == 401
    r = app_client.post("/api/login", json={"password": "correct horse battery"})
    assert r.status_code == 200 and "bis_session" in r.cookies
    sites = app_client.get("/api/websites")
    assert sites.status_code == 200 and any(s["id"] == "collabnix" for s in sites.json())
    assert app_client.get("/api/websites").headers["x-frame-options"] == "DENY"


def test_tampered_session_rejected(app_client):
    app_client.cookies.set("bis_session", api.make_session() + "x")
    assert app_client.get("/api/websites").status_code == 401


def test_login_rate_limited(app_client):
    codes = [app_client.post("/api/login", json={"password": "bad"}).status_code for _ in range(7)]
    assert codes[-1] == 429


def test_cross_origin_post_rejected(app_client):
    r = app_client.post("/api/login", json={"password": "x"}, headers={"origin": "https://evil.example.com"})
    assert r.status_code == 403


def test_input_validation(app_client):
    app_client.post("/api/login", json={"password": "correct horse battery"})
    r = app_client.post("/api/forensics/investigate", json={"domain": "http://127.0.0.1/; rm -rf /"})
    assert r.status_code == 422
