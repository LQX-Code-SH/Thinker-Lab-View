"""训练配置列表（契约 §5.4）。"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter

from thinker_view.backend.config import settings
from thinker_view.backend.schemas import TrainingConfig

router = APIRouter(prefix="/training", tags=["training"])

# 返回给前端的 path 用容器内路径（jobs.build_command 在容器内执行，必须一致）
CONTAINER_DIR = "/thinker_il/scripts/train/tienkung_dex/configs"
HOST_REL = Path("scripts/train/tienkung_dex/configs")


def _config_dir() -> Path | None:
    """容器内默认路径；宿主机直跑时按 data_dir 的父级推导（/thinker_il 的宿主映射）。"""
    for cand in (settings.train_config_dir, settings.data_dir.parent / HOST_REL):
        if Path(cand).is_dir():
            return Path(cand)
    return None


@router.get("/configs", response_model=list[TrainingConfig])
async def configs() -> list[TrainingConfig]:
    """扫描训练配置。目录不可读时返回空数组（契约 §5.4，不阻断页面）。"""
    root = _config_dir()
    if root is None:
        return []
    out: list[TrainingConfig] = []
    for path in sorted(root.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        policy = data.get("policy") or {}
        name = path.name
        out.append(
            TrainingConfig(
                path=f"{CONTAINER_DIR}/{name}",
                name=name,
                target="sim" if "_sim_" in name else "real",
                hand_type="brainco" if "brainco" in name else "inspire",
                action_dim=policy.get("action_dim"),
                steps_default=data.get("steps"),
            )
        )
    return out
