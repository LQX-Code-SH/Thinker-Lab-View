import importlib.util
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from thinker_view.backend.app import app
from thinker_view.backend.robot.rme_client import RmeClient


def test_ws_url_contract() -> None:
    client = RmeClient()
    assert client.ws_base_url(station_url="http://example.invalid:8090") == "ws://example.invalid:8090/ws"
    assert client.ws_base_url(ws_url="wss://gateway.invalid/ws") == "wss://gateway.invalid/ws"
    url = client._ws_url("dex", "status", station_url="http://example.invalid:8090")
    assert url == "ws://example.invalid:8090/ws?device=dex&channel=status"


def test_gateway_config_endpoint_override() -> None:
    with TestClient(app) as client:
        response = client.get(
            "/api/v1/rme/config",
            params={"station_url": "http://example.invalid:8090"},
        )
    assert response.status_code == 200
    payload = response.json()
    assert payload["station_url"] == "http://example.invalid:8090"
    assert payload["ws_url"] == "ws://example.invalid:8090/ws"


def test_sim_gateway_gate_contract() -> None:
    sim_path = Path(
        os.environ.get(
            "THINKER_SIM_BRIDGE",
            str(
                Path(__file__).resolve().parents[4]
                / "thinker_sim"
                / "teleoperation"
                / "bridges"
                / "rme"
                / "rme_sim_bridge.py"
            ),
        )
    )
    if not sim_path.exists():
        pytest.skip("sim bridge source not available in this environment")
    spec = importlib.util.spec_from_file_location("rme_sim_bridge_contract", sim_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    gate = module.GatewayGate("http://127.0.0.1:8000", "tienkung_dex", enabled=False)
    assert gate.check({"type": "estop"})[0] is True
    assert gate.check({"type": "joint_targets", "targets": {}})[0] is True
    assert gate.check({"type": "not_a_control_type"})[0] is False
    assert gate.check({"type": "joint_targets", "version": 2})[0] is False
