"""RME GUI 遥操作录制接口。"""

from __future__ import annotations

from fastapi import APIRouter

from thinker_view.backend.schemas import RecordRequest, RecordStatus
from thinker_view.backend.services.profile_service import DEFAULT_DEX_PROFILE, profile_service
from thinker_view.backend.services.rme_recorder import rme_recorder
from thinker_view.backend.services.robot_config_store import robot_config_store

router = APIRouter(prefix="/recording", tags=["recording"])


@router.post("/start", response_model=RecordStatus)
async def start(request: RecordRequest) -> RecordStatus:
    return await rme_recorder.start(
        request.robot_id,
        request.dataset_name,
        request.task_name,
        request.fps,
        request.max_frames,
        request.rme_device_id,
        state_source=request.state_source,
        action_source=request.action_source,
        cameras=request.cameras,
        state_joints=request.state_joints,
        action_joints=request.action_joints,
        hand_channels=request.hand_channels,
    )


@router.post("/stop", response_model=RecordStatus)
async def stop() -> RecordStatus:
    return await rme_recorder.stop()


@router.post("/rerecord", response_model=RecordStatus)
async def rerecord() -> RecordStatus:
    rme_recorder.rerecord()
    return rme_recorder.status()


@router.get("/status", response_model=RecordStatus)
async def status() -> RecordStatus:
    return rme_recorder.status()


@router.post("/capture", response_model=RecordStatus)
async def capture(message: dict[str, object], robot_id: str = "tienkung_dex") -> RecordStatus:
    """由 ControlGate 放行后调用，把当前控制帧写入录制器。"""
    profile = profile_service.get(robot_id) or DEFAULT_DEX_PROFILE
    config = robot_config_store.get(robot_id) or {}
    joint_names = config.get("observationJoints") or profile.joint_names
    await rme_recorder.record(message, joint_names)
    return rme_recorder.status()
