import os
from pathlib import Path

os.environ["TLE_FILE"] = str(Path(__file__).parent / "data" / "verification.tle")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

client = TestClient(app)
LEO = "LEO TEST CASE 28057"


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_satellites_lists_tle_names():
    body = client.get("/satellites").json()
    assert body["count"] == 2
    assert LEO in body["satellites"]


def test_passes_over_luxembourg():
    response = client.get("/passes", params={"name": LEO, "start": "2006-06-27T00:00:00Z", "hours": 24})
    assert response.status_code == 200
    body = response.json()
    assert body["norad_id"] == 28057
    assert len(body["passes"]) == 5
    best = max(body["passes"], key=lambda p: p["max_elevation_deg"])
    assert abs(best["max_elevation_deg"] - 83.7) < 0.1
    assert best["rise"].startswith("2006-06-27T10:26")


def test_name_lookup_is_case_insensitive():
    response = client.get("/passes", params={"name": LEO.lower(), "start": "2006-06-27T00:00:00Z", "hours": 6})
    assert response.status_code == 200


def test_unknown_satellite_returns_404():
    response = client.get("/passes", params={"name": "NOT A SATELLITE"})
    assert response.status_code == 404


def test_invalid_latitude_is_rejected():
    response = client.get("/passes", params={"name": LEO, "lat": 123})
    assert response.status_code == 422


def test_openapi_schema_is_published():
    schema = client.get("/openapi.json").json()
    assert "/passes" in schema["paths"]
