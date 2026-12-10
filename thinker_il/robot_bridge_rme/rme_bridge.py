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

from command_map import action_to_rme, grouped_action_to_rme
from state_map import rme_to_state
from transport import make_transport

PROFILES = {
    "tienkung_dex": 13,
    "tienkung": 13,
    "walker": 31,
    "walker_s2": 31,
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


def sdk_joint_names(names: list[str], robot_type: str = "tienkung_dex") -> list[str]:
    """把 LeRobot 的仿真关节名（含 .pos）转成 RME SDK 关节名。"""
    map_name = "joint_map_walker_s2.yaml" if robot_type == "walker_s2" else "joint_map_tienkung_dex.yaml"
    map_path = Path("/thinker_il") / map_name
    if not map_path.exists():
        map_path = Path(__file__).with_name(map_name)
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


async def _forward_actions(cmd_socket: Any, transport: Any, config: dict[str, Any], names: list[str]) -> None:
    while True:
        action = await cmd_socket.recv_json()
        if not isinstance(action, dict):
            continue
        for message in grouped_action_to_rme(action, config, names):
            await transport.send(message)


async def _forward_status(transport: Any, status_socket: Any, config: dict[str, Any], names: list[str]) -> None:
    arm_count = len(config.get("right_arm_motor_ids") or [])
    hand_count = len(config.get("right_hand_action_joints") or [])
    if arm_count <= 0:
        arm_count = len(names) - hand_count
    async for frame in transport.statuses():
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


async def run(config: dict[str, Any]) -> int:
    """真实链路：ZMQ action 经 station 下发，station status 回写 ZMQ。"""
    try:
        import zmq
        import zmq.asyncio
    except ImportError as exc:
        print(f"RME shim 依赖缺失: {exc}", file=sys.stderr)
        return 2

    robot_type = str(config.get("robot_type") or config.get("robot_model") or "tienkung_dex")
    dimension = PROFILES.get(robot_type, 13)
    names = sdk_joint_names(joint_names(config, dimension), robot_type)
    device = str(os.environ.get("RME_DEVICE_ID") or config.get("device_id") or config.get("robot_id") or "tienkung_dex")
    transport = make_transport(
        os.environ.get("ROBOT_TRANSPORT", "station"),
        {
            "station_url": os.environ.get("RME_STATION_URL", "http://127.0.0.1:8090"),
            "robot_id": robot_type,
            "device_id": device,
            "cmd_host": "127.0.0.1",
            "cmd_port": int(config.get("zmq_cmd_port", 5559)),
            "status_port": int(config.get("zmq_status_port", 5560)),
            "joint_order": names,
            "arm_count": len(config.get("right_arm_motor_ids") or []),
            "hand_count": len(config.get("right_hand_action_joints") or []),
        },
    )

    context = zmq.asyncio.Context()
    cmd_socket = context.socket(zmq.SUB)
    cmd_socket.setsockopt(zmq.SUBSCRIBE, b"")
    cmd_socket.bind(f"tcp://*:{config.get('zmq_cmd_port', 5559)}")
    status_socket = context.socket(zmq.PUB)
    status_socket.bind(f"tcp://*:{config.get('zmq_status_port', 5560)}")

    try:
        await transport.connect()
        print(f"RME shim 已连接 transport={type(transport).__name__}: device={device}", file=sys.stderr)
        await asyncio.gather(
            _forward_actions(cmd_socket, transport, config, names),
            _forward_status(transport, status_socket, config, names),
        )
    except OSError as exc:
        print(f"RME station 连接失败: {exc}", file=sys.stderr)
        return 3
    finally:
        await transport.close()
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
