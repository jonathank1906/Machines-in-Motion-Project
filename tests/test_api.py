import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient

from backend import main as main_module
from backend.main import app
from backend import config
from backend.commands import EStopActive


@pytest.fixture(autouse=True)
def test_environment(monkeypatch):
    """Set deterministic permissions and limits for the test run."""
    monkeypatch.setattr(config, "ALLOWED_LOCOS", {"60337", "cargo_1"})
    monkeypatch.setattr(config, "ALLOWED_SWITCHES", {"sw1", "sw2"})
    monkeypatch.setattr(config, "MAX_SPEED", 50)
    monkeypatch.setattr(main_module, "BRIDGE_STATUS", {})


@pytest.fixture
def client():
    with patch("backend.main.adapter") as mock_adapter:
        mock_adapter.connect = AsyncMock()
        mock_adapter.disconnect = MagicMock()   # called without await in main.py
        mock_adapter.connected = False          # keeps the heartbeat quiet
        mock_adapter.send_command = AsyncMock()
        mock_adapter.estop_active = False

        mock_adapter.get_state.return_value = {
            "locomotives": {"60337": {"speed": 0, "direction": "forward", "mode": "idle"}},
            "switches": {"sw1": {"state": "straight"}},
        }

        mock_adapter.set_speed = AsyncMock(return_value=30)
        mock_adapter.set_direction = AsyncMock()
        mock_adapter.stop = AsyncMock()
        mock_adapter.emergency_stop_all = AsyncMock()
        mock_adapter.reset_estop = AsyncMock()
        mock_adapter.throw_switch = AsyncMock()
        mock_adapter.set_light = AsyncMock()

        with TestClient(app) as test_client:
            test_client.mock_adapter = mock_adapter
            yield test_client


def test_01_get_allowed_entities(client):
    response = client.get("/api/allowed")
    assert response.status_code == 200
    data = response.json()
    assert "60337" in data["locos"]
    assert "sw1" in data["switches"]
    assert data["max_speed"] == 50


def test_02_get_telemetry_state(client):
    response = client.get("/api/state")
    assert response.status_code == 200
    data = response.json()
    assert "60337" in data["locomotives"]
    assert data["estop"] is False


def test_03_set_speed_valid(client):
    response = client.post("/api/loco/60337/speed/30")
    assert response.status_code == 200
    assert response.json()["speed"] == 30
    client.mock_adapter.set_speed.assert_awaited_once_with("60337", 30)


def test_04_set_speed_returns_applied_speed(client):
    # Clamping itself is tested in test_commands.py (test_speed_capped);
    # here we check that the endpoint returns the speed the adapter applied.
    client.mock_adapter.set_speed.return_value = 50
    response = client.post("/api/loco/60337/speed/100")
    assert response.status_code == 200
    assert response.json()["speed"] == 50
    client.mock_adapter.set_speed.assert_awaited_once_with("60337", 100)


def test_05_set_speed_disallowed_loco(client):
    client.mock_adapter.set_speed.side_effect = PermissionError("loco 'unauthorized' is not available")
    response = client.post("/api/loco/unauthorized/speed/20")
    assert response.status_code == 403


def test_06_set_direction_forward(client):
    response = client.post("/api/loco/60337/direction/forward")
    assert response.status_code == 200
    client.mock_adapter.set_direction.assert_awaited_once_with("60337", True)


def test_07_set_direction_disallowed_loco(client):
    client.mock_adapter.set_direction.side_effect = PermissionError("unauthorized")
    response = client.post("/api/loco/unauthorized/direction/forward")
    assert response.status_code == 403


def test_08_stop_locomotive(client):
    response = client.post("/api/loco/60337/stop")
    assert response.status_code == 200
    client.mock_adapter.stop.assert_awaited_once_with("60337")


def test_09_toggle_light_state(client):
    response = client.post("/api/loco/60337/light/true")
    assert response.status_code == 200
    client.mock_adapter.set_light.assert_awaited_once_with("60337", True)


def test_10_emergency_stop_broadcast(client):
    response = client.post("/api/estop")
    assert response.status_code == 200
    client.mock_adapter.emergency_stop_all.assert_awaited_once()


def test_11_speed_rejected_under_estop_lock(client):
    client.mock_adapter.set_speed.side_effect = EStopActive("emergency stop is active")
    response = client.post("/api/loco/60337/speed/30")
    assert response.status_code == 409


def test_12_throw_switch_valid(client):
    response = client.post("/api/switch/sw1/straight")
    assert response.status_code == 200
    client.mock_adapter.throw_switch.assert_awaited_once_with("sw1", "straight")


def test_13_throw_switch_invalid_position(client):
    client.mock_adapter.throw_switch.side_effect = ValueError("position must be flip, straight or turnout")
    response = client.post("/api/switch/sw1/explode")
    assert response.status_code == 400


def test_14_speed_reports_502_when_rocrail_unreachable(client):
    client.mock_adapter.set_speed.side_effect = ConnectionError("not connected to Rocrail")
    response = client.post("/api/loco/60337/speed/30")
    assert response.status_code == 502
    assert "Rocrail unreachable" in response.json()["detail"]


def test_15_estop_reports_502_when_rocrail_unreachable(client):
    client.mock_adapter.emergency_stop_all.side_effect = ConnectionError("not connected to Rocrail")
    response = client.post("/api/estop")
    assert response.status_code == 502


def test_16_estop_reset(client):
    response = client.post("/api/estop/reset")
    assert response.status_code == 200
    assert response.json() == {"ok": True}
    client.mock_adapter.reset_estop.assert_awaited_once()


def test_17_bridge_status_marks_loco_offline(client):
    response = client.post("/api/bridge/status/60337/offline")
    assert response.status_code == 200
    state = client.get("/api/state").json()
    assert state["locomotives"]["60337"]["status"] == "offline"


def test_18_bridge_status_rejects_unknown_value(client):
    response = client.post("/api/bridge/status/60337/broken")
    assert response.status_code == 400