"""RobotLease：遥操作、部署、回放、推理的统一互斥状态机。"""

from __future__ import annotations

import asyncio
import time
from typing import Literal

LeaseState = Literal["idle", "rme_control", "deploying", "inferencing", "replaying", "estopped"]
OCCUPIED: set[str] = {"rme_control", "deploying", "inferencing", "replaying"}
LEASE_TTL_S = 30.0

REASON_IDLE = "当前无任务占用机器人"
REASON_HELD = "机器人已被其他任务占用"
REASON_ESTOP = "急停生效，控制命令已阻断"


class RobotLease:
    """同一机器人同一时刻只允许一个占用者；estop 是独立高优先级状态。"""

    def __init__(self) -> None:
        self._state: dict[str, LeaseState] = {}
        self._owner: dict[str, str | None] = {}
        self._reason: dict[str, str] = {}
        self._last_seen: dict[str, float] = {}
        self._lock = asyncio.Lock()

    def _expire_locked(self, robot_id: str) -> None:
        """持有者停止心跳超过 TTL 后自动释放，用于页面关闭/浏览器崩溃。"""
        state = self._state.get(robot_id, "idle")
        owner = self._owner.get(robot_id)
        if state not in OCCUPIED or not owner:
            return
        last = self._last_seen.get(robot_id, 0.0)
        if time.monotonic() - last > LEASE_TTL_S:
            self._state[robot_id] = "idle"
            self._owner[robot_id] = None
            self._reason[robot_id] = f"{owner} 心跳超时，租约已自动释放"

    async def acquire(self, robot_id: str, owner: str, state: LeaseState) -> bool:
        if state not in OCCUPIED:
            return False
        async with self._lock:
            self._expire_locked(robot_id)
            current = self._state.get(robot_id, "idle")
            if current == "estopped":
                self._reason[robot_id] = REASON_ESTOP
                return False
            if current != "idle" and self._owner.get(robot_id) != owner:
                self._reason[robot_id] = REASON_HELD
                return False
            self._state[robot_id] = state
            self._owner[robot_id] = owner
            self._last_seen[robot_id] = time.monotonic()
            self._reason[robot_id] = f"{owner} 持有 {state} 租约"
            return True

    async def takeover(self, robot_id: str, owner: str, state: LeaseState) -> bool:
        """显式接管：仅在非急停状态允许，调用方必须完成二次确认。"""
        if state not in OCCUPIED:
            return False
        async with self._lock:
            self._expire_locked(robot_id)
            if self._state.get(robot_id) == "estopped":
                self._reason[robot_id] = REASON_ESTOP
                return False
            self._state[robot_id] = state
            self._owner[robot_id] = owner
            self._last_seen[robot_id] = time.monotonic()
            self._reason[robot_id] = f"{owner} 接管 {state} 租约"
            return True

    async def release(self, robot_id: str, owner: str) -> bool:
        async with self._lock:
            self._expire_locked(robot_id)
            if self._state.get(robot_id, "idle") == "estopped":
                self._reason[robot_id] = REASON_ESTOP
                return False
            if self._owner.get(robot_id) != owner:
                return False
            self._state[robot_id] = "idle"
            self._owner[robot_id] = None
            self._last_seen.pop(robot_id, None)
            self._reason[robot_id] = REASON_IDLE
            return True

    async def heartbeat(self, robot_id: str, owner: str) -> bool:
        async with self._lock:
            self._expire_locked(robot_id)
            if (self._state.get(robot_id) in OCCUPIED
                    and self._owner.get(robot_id) == owner):
                self._last_seen[robot_id] = time.monotonic()
                return True
            return False

    async def set_estop(self, robot_id: str, enabled: bool) -> None:
        """急停可由任意来源触发，清除必须由安全管理员显式调用。"""
        async with self._lock:
            if enabled:
                self._state[robot_id] = "estopped"
                self._owner[robot_id] = None
                self._reason[robot_id] = REASON_ESTOP
            elif self._state.get(robot_id) == "estopped":
                self._state[robot_id] = "idle"
                self._owner[robot_id] = None
                self._reason[robot_id] = REASON_IDLE

    async def info(self, robot_id: str) -> dict[str, object]:
        async with self._lock:
            self._expire_locked(robot_id)
            state = self._state.get(robot_id, "idle")
            return {
                "state": state,
                "owner": self._owner.get(robot_id),
                "reason": self._reason.get(robot_id, REASON_IDLE),
                "can_control": state not in OCCUPIED and state != "estopped",
                "gate_allowed": state in OCCUPIED and state != "estopped",
            }

    async def can_control(self, robot_id: str, owner: str) -> bool:
        async with self._lock:
            self._expire_locked(robot_id)
            state = self._state.get(robot_id, "idle")
            return state != "estopped" and state in OCCUPIED and self._owner.get(robot_id) == owner

    async def state(self, robot_id: str) -> LeaseState:
        async with self._lock:
            self._expire_locked(robot_id)
            return self._state.get(robot_id, "idle")


lease_registry = RobotLease()
