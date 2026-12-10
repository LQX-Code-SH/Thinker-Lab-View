from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from command_map import grouped_action_to_rme  # noqa: E402
from rme_bridge import PROFILES  # noqa: E402

BODY_NAMES = [
    "L_elbow_roll_joint", "L_elbow_yaw_joint", "L_shoulder_pitch_joint",
    "L_shoulder_roll_joint", "L_shoulder_yaw_joint", "L_wrist_pitch_joint",
    "L_wrist_roll_joint", "R_elbow_roll_joint", "R_elbow_yaw_joint",
    "R_shoulder_pitch_joint", "R_shoulder_roll_joint", "R_shoulder_yaw_joint",
    "R_wrist_pitch_joint", "R_wrist_roll_joint", "head_pitch_joint",
    "head_yaw_joint", "waist_yaw_joint",
]


def test_walker_s2_profile_dimension() -> None:
    assert PROFILES["walker_s2"] == 31


def test_walker_s2_body_command_is_flat_joint_targets() -> None:
    config = {"robot_type": "walker_s2"}
    action = {"body": {name: float(index) for index, name in enumerate(BODY_NAMES)}}
    messages = grouped_action_to_rme(action, config, BODY_NAMES)
    assert len(messages) == 1
    assert messages[0]["type"] == "joint_targets"
    assert list(messages[0]["targets"]) == BODY_NAMES
    assert messages[0]["targets"]["head_yaw_joint"] == 15.0
