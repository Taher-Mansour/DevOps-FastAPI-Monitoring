import warnings

warnings.filterwarnings("ignore")

from fastapi.testclient import TestClient  # noqa: E402

from main import app  # noqa: E402

client = TestClient(app)


def test_root():
    r = client.get("/")
    assert r.status_code == 200
    assert r.json() == {"message": "it works !"}


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_version():
    r = client.get("/version")
    assert r.status_code == 200
    assert "version" in r.json()


def test_greeting():
    r = client.get("/greeting", params={"name": "Ayoub"})
    assert r.status_code == 200
    body = r.json()
    assert body["message"] == "Hello, Ayoub"
    assert "hostname" in body and "IP" in body


def test_addition():
    r = client.get("/addition", params={"a": 2, "b": 3})
    assert r.json()["result a+b="] == 5


def test_multiply():
    r = client.post("/multiply", params={"a": 4, "b": 5})
    assert r.json()["result a*b="] == 20


def test_divide_ok():
    r = client.post("/divide", json={"a": 10, "b": 4})
    assert r.json()["result a/b="] == 2.5


def test_divide_by_zero():
    r = client.post("/divide", json={"a": 1, "b": 0})
    assert r.status_code == 400


def test_update_and_remove():
    assert client.put("/update/1", json={"name": "X"}).status_code == 200
    assert client.delete("/remove/1").status_code == 200
    assert client.delete("/remove/1").status_code == 404
    assert client.put("/update/99", json={"name": "X"}).status_code == 404


def test_error_endpoint_returns_500():
    assert client.get("/error").status_code == 500


def test_metrics_exposed():
    client.get("/addition", params={"a": 1, "b": 1})
    r = client.get("/metrics")
    assert r.status_code == 200
    assert "http_requests_total" in r.text
    assert "http_request_duration_seconds_bucket" in r.text
