"""RME 只读客户端：station devices、status、camera 与 UDP beacon。

协议按 RobotMotion-Editor 实际实现解析：station `/api/devices` 返回
`{ok, devices}`；`/ws?device=&channel=status|camera` 转发后端通道；
status 关节在 `jointStates`，camera 帧在 `camera_frame.data`（base64 JPEG）。
"""

from __future__ import annotations

import asyncio
import base64
import json
import time
from typing import Any

import httpx

from thinker_view.backend.config import settings


class RmeClient:
    """只读取 RME 状态，不下发任何控制命令。"""

    def __init__(self) -> None:
        self._timeout = settings.rme_request_timeout

    def station_base_url(self, override: str | None = None) -> str:
        return (override or settings.rme_station_url).rstrip("/")

    def ws_base_url(self, station_url: str | None = None, ws_url: str | None = None) -> str:
        """返回 Gateway WS 基地址；请求级覆盖优先于全局配置。"""
        if ws_url:
            return ws_url.rstrip("/")
        if station_url:
            return f"{station_url.rstrip('/').replace('http', 'ws')}{settings.rme_station_ws_path}"
        if settings.rme_ws_url:
            return settings.rme_ws_url.rstrip("/")
        return f"{settings.rme_station_url.replace('http', 'ws')}{settings.rme_station_ws_path}"

    def _ws_url(
        self,
        device_id: str,
        channel: str = "control",
        station_url: str | None = None,
        ws_url: str | None = None,
    ) -> str:
        base = self.ws_base_url(station_url=station_url, ws_url=ws_url)
        separator = "&" if "?" in base else "?"
        return f"{base}{separator}device={device_id}&channel={channel}"

    async def devices(self, station_url: str | None = None) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            try:
                response = await client.get(f"{self.station_base_url(station_url)}/api/devices")
                response.raise_for_status()
                data = response.json()
            except (httpx.HTTPError, ValueError) as exc:
                print(f"[rme_client] devices 读取失败: {exc}")
                return []
        if isinstance(data, dict) and isinstance(data.get("devices"), list):
            return data["devices"]
        if isinstance(data, list):
            return data
        return []

    async def _ws_frame(self, url: str, want_type: str | None = None, want_camera: str | None = None) -> Any:
        try:
            import websockets
        except ImportError:
            print("[rme_client] websockets 未安装，无法读取 RME 通道")
            return None
        try:
            async with websockets.connect(url, open_timeout=self._timeout) as socket:
                deadline = time.monotonic() + self._timeout
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        return None
                    raw = await asyncio.wait_for(socket.recv(), timeout=remaining)
                    if want_type is None:
                        return raw
                    try:
                        parsed = json.loads(raw)
                    except (TypeError, ValueError):
                        continue
                    if isinstance(parsed, dict) and parsed.get("type") == want_type:
                        if want_camera and parsed.get("camera", "head") != want_camera:
                            continue
                        return raw
        except (OSError, asyncio.TimeoutError, Exception) as exc:
            print(f"[rme_client] WebSocket 读取失败 {url}: {exc}")
            return None

    async def status(
        self,
        device_id: str,
        station_url: str | None = None,
        ws_url: str | None = None,
    ) -> dict[str, Any] | None:
        frame = await self._ws_frame(
            self._ws_url(device_id, "status", station_url=station_url, ws_url=ws_url),
            "status",
        )
        if frame is None:
            return None
        try:
            parsed = json.loads(frame)
        except (TypeError, ValueError) as exc:
            print(f"[rme_client] status 帧解析失败: {exc}")
            return None
        if not isinstance(parsed, dict):
            return None
        states = parsed.get("jointStates")
        if isinstance(states, dict):
            parsed["joint_positions"] = [
                float(value.get("position", 0.0))
                for value in states.values()
                if isinstance(value, dict)
            ]
        return parsed

    async def cameras(
        self,
        device_id: str,
        station_url: str | None = None,
        ws_url: str | None = None,
    ) -> list[dict[str, Any]]:
        """从 RME welcome.cameras 读取相机清单。"""
        frame = await self._ws_frame(
            self._ws_url(device_id, "control", station_url=station_url, ws_url=ws_url),
            "welcome",
        )
        if frame is None:
            return []
        try:
            parsed = json.loads(frame)
        except (TypeError, ValueError):
            return []
        cameras = parsed.get("cameras") if isinstance(parsed, dict) else None
        if not isinstance(cameras, list):
            return []
        return [item for item in cameras if isinstance(item, dict) and item.get("name")]

    async def camera_frame(
        self,
        device_id: str,
        station_url: str | None = None,
        ws_url: str | None = None,
        camera: str = "head",
    ) -> bytes | None:
        frame = await self._ws_frame(
            self._ws_url(device_id, "camera", station_url=station_url, ws_url=ws_url),
            "camera_frame",
            want_camera=camera,
        )
        if frame is None:
            return None
        try:
            parsed = json.loads(frame)
        except (TypeError, ValueError):
            return None
        if not isinstance(parsed, dict) or parsed.get("type") != "camera_frame":
            return None
        data = parsed.get("data")
        if isinstance(data, str):
            return base64.b64decode(data)
        return None

    async def beacons(self, duration: float = 1.0) -> list[dict[str, Any]]:
        """监听 UDP beacon 获取设备发现信息。"""
        found: list[dict[str, Any]] = []
        try:
            transport, protocol = await asyncio.get_running_loop().create_datagram_endpoint(
                lambda: _BeaconProtocol(found),
                local_addr=("0.0.0.0", settings.rme_beacon_port),
            )
        except OSError as exc:
            print(f"[rme_client] beacon 端口占用: {exc}")
            return found
        await asyncio.sleep(duration)
        transport.close()
        return found


class _BeaconProtocol(asyncio.DatagramProtocol):
    def __init__(self, sink: list[dict[str, Any]]) -> None:
        self._sink = sink

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        try:
            payload = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return
        if isinstance(payload, dict):
            self._sink.append({"address": addr[0], "port": addr[1], **payload})


rme_client = RmeClient()
