"""Robot instance config API shared by the UI, recorder and dataset tools."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, HTTPException

from thinker_view.backend.services.robot_config_store import robot_config_store

router = APIRouter(prefix="/robot-configs", tags=["robot-configs"])


@router.get("")
async def list_configs() -> list[dict[str, Any]]:
    return robot_config_store.list()


@router.get("/{robot_id}")
async def get_config(robot_id: str) -> dict[str, Any]:
    config = robot_config_store.get(robot_id)
    if config is None:
        raise HTTPException(status_code=404, detail="robot config not found")
    return config


@router.put("")
async def replace_configs(robots: list[dict[str, Any]] = Body(...)) -> list[dict[str, Any]]:
    return robot_config_store.replace(robots)


@router.delete("/{robot_id}")
async def delete_config(robot_id: str) -> list[dict[str, Any]]:
    return robot_config_store.replace(
        [robot for robot in robot_config_store.list() if robot.get("id") != robot_id]
    )
