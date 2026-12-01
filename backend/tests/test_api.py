from __future__ import annotations

from app.main import app
from fastapi.testclient import TestClient

client = TestClient(app)


def test_health_endpoint() -> None:
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_presets_and_simulate_endpoints() -> None:
    presets_resp = client.get("/api/presets")
    assert presets_resp.status_code == 200
    presets = presets_resp.json()
    assert "consumer_turnaround" in presets
    assert "b2b_collaboration" in presets

    payload = presets["consumer_turnaround"]
    payload["monte_carlo"]["n_paths"] = 60
    sim_resp = client.post("/api/simulate", json=payload)
    assert sim_resp.status_code == 200
    data = sim_resp.json()
    assert len(data["deterministic"]["quarters"]) == 20
    assert data["monte_carlo"]["n_paths"] == 60


def test_sensitivity_endpoint() -> None:
    presets = client.get("/api/presets").json()
    resp = client.post(
        "/api/sensitivity",
        json={
            "base_case": presets["b2b_collaboration"],
            "arpu_uplift_values": [0.0, 0.15],
            "churn_shock_bps_values": [-50.0, 50.0],
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["grid"]) == 2
    assert len(body["grid"][0]) == 2
