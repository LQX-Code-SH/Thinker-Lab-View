"""南向执行层抽象：上层只依赖 RobotTransport，不关心真机/仿真实现。"""

from __future__ import annotations

import asyncio
import json
import os
from typing import Any, AsyncIterator, Protocol, runtime_checkable


@runtime_checkable
class RobotTransport(Protocol):
    """RME 控制面统一接口。

    北向消息（joint_targets / hand_targets / status / estop）保持不变；
    真机 ROS2 Bridge2 与仿真 Isaac ZMQ 各自实现这个协议。
    """

    async def connect(self) -> None:
        """建立控制通道与状态通道。"""

    async def send(self, message: dict[str, Any]) -> None:
        """发送一条 RME 控制消息。"""

    def statuses(self) -> AsyncIterator[dict[str, Any]]:
        """持续产出 RME status 帧。"""

    async def close(self) -> None:
        """释放连接。"""


def station_ws_url(station: str, device: str, channel: str) -> str:
    base = station.replace("http://", "ws://").replace("https://", "wss://")
    return f"{base}/ws?device={device}&channel={channel}"


class StationTransport:
    """通过 RME station 的 control/status WebSocket 实现 RobotTransport。"""

    def __init__(self, station: str, device: str) -> None:
        self.station = station
        self.device = device
        self._control: Any = None
        self._status: Any = None
        self._drain_task: Any = None

    async def connect(self) -> None:
        import websockets

        control_url = station_ws_url(self.station, self.device, "control")
        status_url = station_ws_url(self.station, self.device, "status")
        self._control = await websockets.connect(control_url, open_timeout=5)
        self._status = await websockets.connect(status_url, open_timeout=5)
        self._drain_task = asyncio.create_task(self._drain_control())

    async def send(self, message: dict[str, Any]) -> None:
        if self._control is None:
            raise RuntimeError("StationTransport 尚未连接")
        await self._control.send(json.dumps(message))

    async def statuses(self) -> AsyncIterator[dict[str, Any]]:
        if self._status is None:
            raise RuntimeError("StationTransport 尚未连接")
        async for raw in self._status:
            try:
                frame = json.loads(raw)
            except (TypeError, ValueError):
                continue
            if isinstance(frame, dict) and frame.get("type") == "status":
                yield frame

    async def _drain_control(self) -> None:
        try:
            async for _ in self._control:
                pass
        except Exception:
            return

    async def close(self) -> None:
        if self._drain_task is not None:
            self._drain_task.cancel()
        for socket in (self._control, self._status):
            if socket is not None:
                await socket.close()
        self._control = None
        self._status = None
        self._drain_task = None


DEVICE_ALIASES = {
    "tienkung_dex": "sim-tienkung-dex",
    "tienkung": "sim-tienkung-dex",
    "walker_s2": "sim-walker-s2",
    "walker_c1": "sim-walker-c1",
    "tienkung_pro": "sim-tienkung-pro",
}


def resolve_device_id(robot_id: str, override: str | None = None) -> str:
    if override:
        return override
    return DEVICE_ALIASES.get(robot_id, robot_id)


class ZmqSocketTransport:
    """ZMQ 直连 transport 的公共实现。"""

    def __init__(
        self,
        cmd_host: str,
        cmd_port: int,
        status_host: str,
        status_port: int,
    ) -> None:
        self.cmd_endpoint = f"tcp://{cmd_host}:{cmd_port}"
        self.status_endpoint = f"tcp://{status_host}:{status_port}"
        self._context: Any = None
        self._cmd: Any = None
        self._status: Any = None

    async def connect(self) -> None:
        import zmq
        import zmq.asyncio

        self._context = zmq.asyncio.Context()
        self._cmd = self._context.socket(zmq.PUB)
        self._cmd.connect(self.cmd_endpoint)
        self._status = self._context.socket(zmq.SUB)
        self._status.setsockopt(zmq.SUBSCRIBE, b"")
        self._status.connect(self.status_endpoint)

    async def statuses(self) -> AsyncIterator[dict[str, Any]]:
        if self._status is None:
            raise RuntimeError(f"{type(self).__name__} 尚未连接")
        while True:
            frame = await self._status.recv_json()
            if isinstance(frame, dict):
                yield frame

    async def close(self) -> None:
        for socket in (self._cmd, self._status):
            if socket is not None:
                socket.close(linger=0)
        if self._context is not None:
            self._context.term()
        self._cmd = None
        self._status = None
        self._context = None


class IsaacZmqTransport(ZmqSocketTransport):
    """直连 Isaac Sim ZMQ（默认 5755 命令 / 5756 状态）。"""

    def __init__(
        self,
        host: str = "127.0.0.1",
        cmd_port: int = 5755,
        status_port: int = 5756,
    ) -> None:
        super().__init__(host, cmd_port, host, status_port)
        self.joint_map = self._load_joint_map()

    @staticmethod
    def _load_joint_map() -> dict[str, str]:
        from pathlib import Path

        path = Path("/thinker_il/joint_map_tienkung_dex.yaml")
        if not path.exists():
            path = Path(__file__).with_name("joint_map_tienkung_dex.yaml")
        if not path.exists():
            return {}
        import yaml

        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return data.get("joint_targets") or {}

    async def send(self, message: dict[str, Any]) -> None:
        if self._cmd is None:
            raise RuntimeError("IsaacZmqTransport 尚未连接")
        if message.get("type") == "joint_targets":
            targets = message.get("targets") or {}
            sim_targets = {
                self.joint_map.get(name, name): float(value)
                for name, value in targets.items()
                if name in self.joint_map
            }
            if sim_targets:
                await self._cmd.send_json(sim_targets)
            return
        await self._cmd.send_json(message)


class Ros2ZmqTransport(ZmqSocketTransport):
    """直连真机 ROS2 Bridge2 的 ZMQ 契约（5559 命令 / 5560 状态）。"""

    def __init__(
        self,
        host: str = "127.0.0.1",
        cmd_port: int = 5559,
        status_port: int = 5560,
        joint_order: list[str] | None = None,
        arm_count: int = 7,
        hand_count: int = 6,
    ) -> None:
        super().__init__(host, cmd_port, host, status_port)
        self.joint_order = joint_order or []
        self.arm_count = arm_count
        self.hand_count = hand_count

    async def send(self, message: dict[str, Any]) -> None:
        if self._cmd is None:
            raise RuntimeError("Ros2ZmqTransport 尚未连接")
        if message.get("type") == "joint_targets":
            values = [float(message.get("targets", {}).get(name, 0.0)) for name in self.joint_order]
            grouped = {
                "right_arm": values[: self.arm_count],
                "right_hand": values[self.arm_count : self.arm_count + self.hand_count],
                "ts": message.get("ts"),
            }
            await self._cmd.send_json(grouped)
            return
        await self._cmd.send_json(message)


def make_transport(kind: str, config: dict[str, Any]) -> RobotTransport:
    """按配置构造具体 transport。默认 station 覆盖真机与仿真。"""
    kind = kind or "station"
    if kind == "station":
        return StationTransport(
            str(config.get("station_url") or os.environ.get("RME_STATION_URL", "http://127.0.0.1:8090")),
            resolve_device_id(
                str(config.get("robot_id") or "tienkung_dex"),
                config.get("device_id"),
            ),
        )
    if kind == "isaac":
        return IsaacZmqTransport(
            str(config.get("cmd_host") or "127.0.0.1"),
            int(config.get("cmd_port") or 5755),
            int(config.get("status_port") or 5756),
        )
    if kind == "ros2":
        return Ros2ZmqTransport(
            str(config.get("cmd_host") or "127.0.0.1"),
            int(config.get("cmd_port") or 5559),
            int(config.get("status_port") or 5560),
            list(config.get("joint_order") or []),
            int(config.get("arm_count") or 7),
            int(config.get("hand_count") or 6),
        )
    raise ValueError(f"未知 ROBOT_TRANSPORT: {kind}")
