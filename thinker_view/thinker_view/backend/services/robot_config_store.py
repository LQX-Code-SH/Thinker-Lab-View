"""Robot instance configuration persistence.

The frontend owns the shape of each robot config (identity, joints, cameras,
capture spec).  The backend stores the list as-is in a small JSON file so the
recorder and dataset tools can consume the same contract.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from thinker_view.backend.config import settings

_CONFIG_FILE = "robot_configs.json"

# UI 使用 URDF 模型关节名，RME status/actionEcho 使用 SDK 关节名。
MODEL_TO_SDK_JOINTS = {
    "shoulder_pitch_l_joint": "left_shoulder_pitch",
    "shoulder_roll_l_joint": "left_shoulder_roll",
    "shoulder_yaw_l_joint": "left_shoulder_yaw",
    "elbow_pitch_l_joint": "left_elbow_pitch",
    "elbow_yaw_l_joint": "left_wrist_yaw",
    "wrist_pitch_l_joint": "left_wrist_pitch",
    "wrist_roll_l_joint": "left_wrist_roll",
    "shoulder_pitch_r_joint": "right_shoulder_pitch",
    "shoulder_roll_r_joint": "right_shoulder_roll",
    "shoulder_yaw_r_joint": "right_shoulder_yaw",
    "elbow_pitch_r_joint": "right_elbow_pitch",
    "elbow_yaw_r_joint": "right_wrist_yaw",
    "wrist_pitch_r_joint": "right_wrist_pitch",
    "wrist_roll_r_joint": "right_wrist_roll",
    "head_pitch_joint": "head_pitch",
    "head_yaw_joint": "head_yaw",
    "waist_pitch_joint": "waist_pitch",
    "waist_roll_joint": "waist_roll",
    "waist_yaw_joint": "waist_yaw",
    "left_thumb_metacarpal_joint": "left_thumb_metacarpal",
    "left_thumb_proximal_joint": "left_thumb_proximal",
    "left_index_proximal_joint": "left_index_proximal",
    "left_middle_proximal_joint": "left_middle_proximal",
    "left_ring_proximal_joint": "left_ring_proximal",
    "left_pinky_proximal_joint": "left_pinky_proximal",
    "right_thumb_metacarpal_joint": "right_thumb_metacarpal",
    "right_thumb_proximal_joint": "right_thumb_proximal",
    "right_index_proximal_joint": "right_index_proximal",
    "right_middle_proximal_joint": "right_middle_proximal",
    "right_ring_proximal_joint": "right_ring_proximal",
    "right_pinky_proximal_joint": "right_pinky_proximal",
}


def sdk_joint_names(names: list[str]) -> list[str]:
    return [MODEL_TO_SDK_JOINTS.get(name, name) for name in names]


class RobotConfigStore:
    def __init__(self, path: Path | None = None) -> None:
        self._path = path or (settings.config_dir / _CONFIG_FILE)

    def list(self) -> list[dict[str, Any]]:
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        if isinstance(data, dict):
            data = data.get("robots")
        if not isinstance(data, list):
            return []
        return [item for item in data if isinstance(item, dict)]

    def replace(self, robots: list[dict[str, Any]]) -> list[dict[str, Any]]:
        cleaned = [item for item in robots if isinstance(item, dict) and item.get("id")]
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps({"robots": cleaned}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp.replace(self._path)
        return cleaned

    def get(self, robot_id: str) -> dict[str, Any] | None:
        for robot in self.list():
            if robot.get("id") == robot_id:
                return robot
        return None


robot_config_store = RobotConfigStore()
