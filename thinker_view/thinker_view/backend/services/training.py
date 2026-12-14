"""LeRobot 训练命令构造与 docker exec 前缀。"""

from __future__ import annotations

from thinker_view.backend.config import settings
from thinker_view.backend.schemas import JobCreateRequest

# 契约 §7.2：M1 是 TienKung Dex 仿真 + Inspire 主链路，
# 原默认值指向 real + brainco 13d 配置，会直接训练失败或维度不符。
DEFAULT_CONFIG = (
    "/thinker_il/scripts/train/tienkung_dex/configs/"
    "train_config_tienkung_dex_sim_pick_apple.json"
)


def build_command(request: JobCreateRequest) -> list[str]:
    """生成容器内可执行的 LeRobot 训练命令。"""
    config = request.config_path or DEFAULT_CONFIG
    argv = [settings.train_python, "-m", "lerobot.scripts.lerobot_train", "--config_path", config]
    if request.dataset:
        argv += ["--dataset.repo_id", request.dataset]
        argv += ["--dataset.root", f"/thinker_il/dataset/{request.dataset}"]
    output = request.output_dir or f"/thinker_il/model/{request.dataset}_act"
    argv += ["--output_dir", output]
    if request.steps is not None:
        argv += ["--steps", str(request.steps)]
    if request.batch_size is not None:
        argv += ["--batch_size", str(request.batch_size)]
    if request.save_freq is not None:
        argv += ["--save_freq", str(request.save_freq)]
    if request.resume:
        argv += ["--resume", "true"]
    return argv


def with_container_prefix(argv: list[str]) -> list[str]:
    """把训练命令包进常驻训练容器。"""
    return ["docker", "exec", "-i", settings.train_container, *argv]
