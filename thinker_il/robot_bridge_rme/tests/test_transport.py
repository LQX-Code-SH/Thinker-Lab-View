from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from command_map import grouped_action_to_rme  # noqa: E402
from transport import (  # noqa: E402
    IsaacZmqTransport,
    RobotTransport,
    Ros2ZmqTransport,
    StationTransport,
    make_transport,
    resolve_device_id,
    station_ws_url,
)


def test_station_ws_url() -> None:
    assert station_ws_url("http://127.0.0.1:8090", "sim-tienkung-dex", "control") == (
        "ws://127.0.0.1:8090/ws?device=sim-tienkung-dex&channel=control"
    )
    assert station_ws_url("https://lab.example", "tienkung_dex", "status") == (
        "wss://lab.example/ws?device=tienkung_dex&channel=status"
    )


def test_station_transport_implements_protocol() -> None:
    transport = StationTransport("http://127.0.0.1:8090", "sim-tienkung-dex")
    assert isinstance(transport, RobotTransport)


def test_grouped_action_to_rme_splits_arm_and_hand() -> None:
    config = {
        "right_arm_motor_ids": [21, 22, 23, 24, 25, 26, 27],
        "right_hand_action_joints": [f"finger_{i}" for i in range(6)],
        "hand_variant": "brainco",
    }
    names = [f"arm_{i}" for i in range(7)] + [f"finger_{i}" for i in range(6)]
    action = {
        "right_arm": [0.1] * 7,
        "right_hand": [0.0, 0.5, 1.0, 0.0, 0.5, 1.0],
    }
    messages = grouped_action_to_rme(action, config, names)
    assert [m["type"] for m in messages] == ["joint_targets", "hand_targets"]
    assert messages[0]["targets"] == {f"arm_{i}": 0.1 for i in range(7)}
    assert messages[1]["targets"] == [1, 500, 1000, 1, 500, 1000]


def test_concrete_transports_implement_protocol() -> None:
    assert isinstance(
        IsaacZmqTransport("127.0.0.1", 5755, 5756), RobotTransport
    )
    assert isinstance(
        Ros2ZmqTransport("127.0.0.1", 5559, 5560), RobotTransport
    )


def test_resolve_device_id() -> None:
    assert resolve_device_id("tienkung_dex") == "sim-tienkung-dex"
    assert resolve_device_id("tienkung_dex", "tienkung_dex") == "tienkung_dex"
    assert resolve_device_id("unknown_robot") == "unknown_robot"


def test_make_transport_factory() -> None:
    config = {
        "station_url": "http://127.0.0.1:8090",
        "robot_id": "tienkung_dex",
        "cmd_port": 5755,
        "status_port": 5756,
    }
    assert isinstance(make_transport("station", config), StationTransport)
    assert isinstance(make_transport("isaac", config), IsaacZmqTransport)
    assert isinstance(make_transport("ros2", config), Ros2ZmqTransport)
