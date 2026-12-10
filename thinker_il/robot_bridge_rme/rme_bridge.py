"""LeRobot ↔ RME shim：ZMQ action/status 经 station 北向协议双向转发。"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

from command_map import action_to_rme, estop_to_rme, grouped_action_to_rme
from state_map import rme_to_state

PROFILES = {
    "tienkung_dex": 13,
    "tienkung": 13,
    "walker": 31,
    "walker_c1": 26,
}


def load_config(path: str) -> dict[str, Any]:
    candidate = Path(path)
    try:
        if candidate.exists():
            return json.loads(candidate.read_text(encoding="utf-8"))
    except OSError:
        pass
    try:
        value = json.loads(path)
    except (TypeError, ValueError) as exc:
        raise FileNotFoundError(f"桥接配置不存在且不是合法 JSON: {path[:120]}") from exc
    if not isinstance(value, dict):
        raise ValueError("桥接配置必须是 JSON 对象")
    return value


def joint_names(config: dict[str, Any], action_dim: int) -> list[str]:
    names = config.get("all_joints") or config.get("joint_names") or []
    if isinstance(names, list) and len(names) == action_dim:
        return [str(name) for name in names]
    names = config.get("joint_names") or config.get("all_joints") or []
    if isinstance(names, list) and len(names) == action_dim:
        return [str(name) for name in names]
    return [f"joint_{index}" for index in range(action_dim)]


def sdk_joint_names(names: list[str]) -> list[str]:
    """把 LeRobot 的仿真关节名（含 .pos）转成 RME SDK 关节名。"""
    map_path = Path("/thinker_il/joint_map_tienkung_dex.yaml")
    if not map_path.exists():
        map_path = Path(__file__).with_name("joint_map_tienkung_dex.yaml")
    if not map_path.exists():
        return names
    import yaml
    mapping = yaml.safe_load(map_path.read_text(encoding="utf-8")) or {}
    reverse = mapping.get("state_to_sdk") or {}
    converted: list[str] = []
    for name in names:
        key = name[:-4] if name.endswith(".pos") else name
        converted.append(str(reverse.get(key, name)))
    return converted


def station_url(station: str, device: str, channel: str) -> str:
    base = station.replace("http://", "ws://").replace("https://", "wss://")
    return f"{base}/ws?device={device}&channel={channel}"


async def dry_run(config: dict[str, Any]) -> int:
    robot_type = str(config.get("robot_type") or config.get("robot_model") or "tienkung_dex")
    dimension = PROFILES.get(robot_type, 13)
    names = joint_names(config, dimension)
    command = action_to_rme([0.0] * dimension, names)
    state = rme_to_state({"joint_positions": [0.0] * dimension}, names)
    print(
        json.dumps(
            {
                "status": "ok",
                "robot_type": robot_type,
                "action_dim": dimension,
                "transport": os.environ.get("ROBOT_TRANSPORT", "rme"),
                "command_type": command["type"],
                "state_dim": len(state),
                "station": os.environ.get("RME_STATION_URL", "http://127.0.0.1:8090"),
            },
            ensure_ascii=False,
        )
    )
    return 0


async def _forward_actions(cmd_socket: Any, control_ws: Any, config: dict[str, Any], names: list[str]) -> None:
    while True:
        action = await cmd_socket.recv_json()
        if not isinstance(action, dict):
            continue
        for message in grouped_action_to_rme(action, config, names):
            await control_ws.send(json.dumps(message))


async def _forward_status(status_ws: Any, status_socket: Any, config: dict[str, Any], names: list[str]) -> None:
    arm_count = len(config.get("right_arm_motor_ids") or [])
    hand_count = len(config.get("right_hand_action_joints") or [])
    if arm_count <= 0:
        arm_count = len(names) - hand_count
    while True:
        raw = await status_ws.recv()
        try:
            frame = json.loads(raw)
        except (TypeError, ValueError):
            continue
        if not isinstance(frame, dict) or frame.get("type") != "status":
            continue
        flat = rme_to_state(frame, names)
        if len(flat) < len(names):
            continue
        grouped = {
            "right_arm": flat[:arm_count],
            "right_hand": flat[arm_count : arm_count + hand_count],
            "ts": time.time(),
            "estop": bool(frame.get("estop", False)),
        }
        await status_socket.send_json(grouped)


async def _drain(ws: Any) -> None:
    try:
        async for _ in ws:
            pass
    except Exception:
        return


async def run(config: dict[str, Any]) -> int:
    """真实链路：ZMQ action 经 station 下发，station status 回写 ZMQ。"""
    try:
        import websockets
        import zmq
        import zmq.asyncio
    except ImportError as exc:
        print(f"RME shim 依赖缺失: {exc}", file=sys.stderr)
        return 2

    robot_type = str(config.get("robot_type") or config.get("robot_model") or "tienkung_dex")
    dimension = PROFILES.get(robot_type, 13)
    names = sdk_joint_names(joint_names(config, dimension))
    device = str(os.environ.get("RME_DEVICE_ID") or config.get("device_id") or config.get("robot_id") or "tienkung_dex")
    station = os.environ.get("RME_STATION_URL", "http://127.0.0.1:8090")
    control_url = station_url(station, device, "control")
    status_url = station_url(station, device, "status")

    context = zmq.asyncio.Context()
    cmd_socket = context.socket(zmq.SUB)
    cmd_socket.setsockopt(zmq.SUBSCRIBE, b"")
    cmd_socket.bind(f"tcp://*:{config.get('zmq_cmd_port', 5559)}")
    status_socket = context.socket(zmq.PUB)
    status_socket.bind(f"tcp://*:{config.get('zmq_status_port', 5560)}")

    try:
        async with websockets.connect(control_url, open_timeout=5) as control_ws, \
                   websockets.connect(status_url, open_timeout=5) as status_ws:
            print(f"RME shim 已连接 station: device={device}, control={control_url}", file=sys.stderr)
            await asyncio.gather(
                _forward_actions(cmd_socket, control_ws, config, names),
                _forward_status(status_ws, status_socket, config, names),
                _drain(control_ws),
            )
    except OSError as exc:
        print(f"RME station 连接失败: {exc}", file=sys.stderr)
        return 3
    finally:
        cmd_socket.close(linger=0)
        status_socket.close(linger=0)
        context.term()
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="LeRobot ↔ RME bridge shim")
    parser.add_argument("--config", required=True, help="LeRobot robot config JSON")
    parser.add_argument("--dry-run", action="store_true", help="只校验映射，不连接真机")
    args = parser.parse_args()
    config = load_config(args.config)
    code = asyncio.run(dry_run(config) if args.dry_run else run(config))
    raise SystemExit(code)


if __name__ == "__main__":
    main()
