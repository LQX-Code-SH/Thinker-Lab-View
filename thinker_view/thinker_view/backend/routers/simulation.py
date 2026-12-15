"""仿真容器管理接口。"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from thinker_view.backend.schemas import (
    CollectRequest,
    SimulationActionResult,
    SimulationOption,
    SimulationStatus,
    TaskInfo,
)
from thinker_view.backend.services.collect_service import collect_service
from thinker_view.backend.services.simulation_service import simulation_service

router = APIRouter(prefix="/simulation", tags=["simulation"])


@router.get("/options", response_model=list[SimulationOption])
async def options() -> list[SimulationOption]:
    return simulation_service.options()


@router.get("/status", response_model=SimulationStatus)
async def status() -> SimulationStatus:
    return await simulation_service.status()


@router.post("/container/start", response_model=SimulationActionResult)
async def container_start() -> SimulationActionResult:
    ok, action, output = await simulation_service.start_container()
    return SimulationActionResult(ok=ok, action=action, output=output)


@router.post("/container/stop", response_model=SimulationActionResult)
async def container_stop() -> SimulationActionResult:
    ok, action, output = await simulation_service.stop()
    return SimulationActionResult(ok=ok, action="container-stop", output=output)


@router.post("/container/restart", response_model=SimulationActionResult)
async def container_restart() -> SimulationActionResult:
    ok, action, output = await simulation_service.restart_container()
    return SimulationActionResult(ok=ok, action=action, output=output)


@router.post("/container/recreate", response_model=SimulationActionResult)
async def container_recreate() -> SimulationActionResult:
    """契约 §5.1.1：`docker start` 改不了已存在容器的 env，

    域隔离未生效时用本接口强制重建（compose up --force-recreate）。
    """
    ok, action, output = await simulation_service.recreate_container()
    return SimulationActionResult(ok=ok, action=action, output=output)


@router.post("/start", response_model=SimulationActionResult)
async def start(scene: str | None = None) -> SimulationActionResult:
    ok, action, output = await simulation_service.start(scene)
    return SimulationActionResult(ok=ok, action=action, output=output)


@router.post("/stop", response_model=SimulationActionResult)
async def stop() -> SimulationActionResult:
    ok, action, output = await simulation_service.stop()
    return SimulationActionResult(ok=ok, action=action, output=output)


@router.get("/logs")
async def logs(tail: int = 200) -> dict[str, object]:
    ok, output = await simulation_service.logs(tail)
    return {"ok": ok, "logs": output}


# ---------------------------------------------------------------- 采集（契约 §5.1）
@router.post("/collect", response_model=TaskInfo)
async def collect_start(request: CollectRequest) -> TaskInfo:
    """包装 `save_data.sh --batch <episodes>`；场景未运行或域未隔离时拒绝。"""
    task, error = await collect_service.start(request)
    if task is None:
        # 参数非法 422，前置条件冲突 409（契约 §5.1 错误表）
        detail = error or ""
        status_code = 422 if (detail.startswith("集数须在") or detail.startswith("未知仿真场景")) else 409
        raise HTTPException(status_code=status_code, detail=detail or "采集启动失败")
    return task


@router.get("/collect/{task_id}", response_model=TaskInfo)
async def collect_status(task_id: str) -> TaskInfo:
    task = collect_service.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"采集任务不存在: {task_id}")
    return task


@router.post("/collect/{task_id}/stop", response_model=TaskInfo)
async def collect_stop(task_id: str) -> TaskInfo:
    task = collect_service.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"采集任务不存在: {task_id}")
    if not await collect_service.stop(task_id):
        raise HTTPException(status_code=409, detail="任务已结束，无法停止")
    return task
