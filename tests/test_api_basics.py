import importlib
import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db_path = (tmp_path / "test.db").resolve()
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret")
    monkeypatch.setenv("SENTIMENT_SERVICE_URL", "http://127.0.0.1:1/analyze")
    monkeypatch.setenv("SENTIMENT_SERVICE_INFO_URL", "http://127.0.0.1:1/info")
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)

    import app as app_module

    app_module = importlib.reload(app_module)
    flask_app = app_module.app
    flask_app.config["TESTING"] = True

    with flask_app.app_context():
        app_module.bootstrap_done = False
        app_module.bootstrap_database()

    with flask_app.test_client() as test_client:
        yield test_client


def test_health_endpoint(client):
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["status"] == "ok"
    assert payload["service"] == "topicflow-app"


def test_stats_endpoint(client):
    response = client.get("/api/stats")
    assert response.status_code == 200
    payload = response.get_json()
    assert "version" in payload
    assert "request_count" in payload
    assert "status_codes" in payload
    assert "sentiment" in payload


def test_register_and_login(client):
    register_payload = {
        "username": "test_user_01",
        "email": "test_user_01@example.com",
        "password": "123456",
    }
    register_response = client.post("/api/register", json=register_payload)
    assert register_response.status_code == 201
    register_data = register_response.get_json()
    assert register_data["user"]["role"] == "user"
    assert register_data["access_token"]

    login_response = client.post(
        "/api/login",
        json={"username": register_payload["username"], "password": register_payload["password"]},
    )
    assert login_response.status_code == 200
    login_data = login_response.get_json()
    assert login_data["access_token"]
    assert login_data["user"]["username"] == register_payload["username"]


def test_admin_analytics_requires_token(client):
    response = client.get("/api/analytics/topics")
    assert response.status_code == 401
