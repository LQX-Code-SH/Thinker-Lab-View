"""LeRobot action → RME 控制命令映射（真实扁平协议）。"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

BRAINCO_CODE_MIN, BRAINCO_CODE_MAX = 1, 1000


def action_to_rme(action: list[float], joint_names: list[str]) -> dict[str, Any]:
    """把 LeRobot action 映射为 RME `joint_targets`，目标为顶层 targets 字典。"""
    if len(action) != len(joint_names):
        raise ValueError(f"action 维度 {len(action)} 与关节数 {len(joint_names)} 不一致")
    return {
        "type": "joint_targets",
        "targets": {name: float(value) for name, value in zip(joint_names, action)},
        "requestId": uuid4().hex,
    }


def estop_to_rme() -> dict[str, Any]:
    return {"type": "estop", "requestId": uuid4().hex}


def hand_code(value: float, hand_variant: str = "brainco") -> int:
    """把 BrainCo 闭合度 [0,1] 映射为通道码。"""
    ratio = min(max(float(value), 0.0), 1.0)
    if hand_variant == "brainco":
        return int(round(BRAINCO_CODE_MIN + ratio * (BRAINCO_CODE_MAX - BRAINCO_CODE_MIN)))
    return int(round(ratio * BRAINCO_CODE_MAX))


def grouped_action_to_rme(
    action: dict[str, Any], config: dict[str, Any], joint_names: list[str]
) -> list[dict[str, Any]]:
    """把 LeRobot 分组 ZMQ action 映射为一组 RME 控制消息。

    - `right_arm` → `joint_targets`（SDK 关节名 → rad）
    - `right_hand` → `hand_targets`（BrainCo 通道码）
    """
    robot_type = str(config.get("robot_type") or config.get("robot_model") or "")
    if robot_type == "walker_s2":
        values: list[float] = []
        body = action.get("body")
        if isinstance(body, dict):
            values.extend(float(body.get(name, 0.0)) for name in joint_names)
        elif isinstance(body, list):
            values.extend(float(value) for value in body)
        else:
            for key in ("right_arm", "left_arm", "head", "waist", "right_hand", "left_hand"):
                values.extend(float(value) for value in (action.get(key) or []))
        if len(values) < len(joint_names):
            values.extend([0.0] * (len(joint_names) - len(values)))
        return [action_to_rme(values[: len(joint_names)], joint_names)]

    arm_count = len(config.get("right_arm_motor_ids") or [])
    hand_count = len(config.get("right_hand_action_joints") or [])
    if arm_count <= 0:
        arm_count = len(joint_names) - hand_count
    arm_count = max(0, min(arm_count, len(joint_names)))

    messages: list[dict[str, Any]] = []
    arm_values = action.get("right_arm") or []
    arm_targets = {
        name: float(value)
        for name, value in zip(joint_names[:arm_count], arm_values)
    }
    if arm_targets:
        messages.append(
            {
                "type": "joint_targets",
                "targets": arm_targets,
                "requestId": uuid4().hex,
            }
        )

    hand_values = action.get("right_hand") or []
    if hand_values:
        variant = str(config.get("hand_variant") or "brainco")
        messages.append(
            {
                "type": "hand_targets",
                "side": "right",
                "targets": [hand_code(value, variant) for value in hand_values],
                "requestId": uuid4().hex,
            }
        )
    return messages
