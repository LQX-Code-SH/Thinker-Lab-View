"""仿真容器管理接口。"""

from __future__ import annotations

from fastapi import APIRouter

from thinker_view.backend.schemas import SimulationActionResult, SimulationOption, SimulationStatus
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
