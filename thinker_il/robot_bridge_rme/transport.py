"""南向执行层抽象：上层只依赖 RobotTransport，不关心真机/仿真实现。"""

from __future__ import annotations

import asyncio
import json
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
