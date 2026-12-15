"""统一配置：路径、RME 集成、端口、超时与安全参数。"""

from __future__ import annotations

import os
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LABVIEW_", env_file=".env", extra="ignore")

    app_name: str = "Thinker-IL-LabView"
    api_prefix: str = "/api/v1"
    host: str = "0.0.0.0"
    port: int = 8000

    data_dir: Path = Field(default=Path("/thinker_il/dataset"))
    output_dir: Path = Field(default=Path("/thinker_il/output"))
    model_dir: Path = Field(default=Path("/thinker_il/model"))
    config_dir: Path = Field(default=Path("/thinker_il/config"))
    cert_dir: Path = Field(default=Path("/certs"))
    frontend_dir: Path | None = None

    rme_root: Path = Field(default=Path("/opt/RobotMotion-Editor"))
    robot_transport: str = Field(default="rme")
    execution_target: str = Field(default="docker")
    rme_mode: str = Field(default="embedded")
    rme_gui_url: str = Field(default="http://127.0.0.1:3000")
    rme_station_url: str = Field(default="http://127.0.0.1:8090")
    rme_ws_url: str = Field(default="")
    rme_station_ws_path: str = Field(default="/ws")
    rme_control_port: int = Field(default=8081)
    rme_status_port: int = Field(default=8082)
    rme_camera_port: int = Field(default=8083)
    rme_beacon_port: int = Field(default=45678)
    rme_request_timeout: float = Field(default=5.0)

    # 与 docker-compose.yml 的 train 服务 container_name 一致（原默认 thinker-labview-train
    # 是历史遗留，本仓库实际容器名为 thinker-train；可用 LABVIEW_TRAIN_CONTAINER 覆盖）。
    train_container: str = Field(default="thinker-train")
    train_python: str = Field(default="/lerobot/.venv/bin/python")
    docker_socket: str = Field(default="/var/run/docker.sock")
    sim_container: str = Field(default="thinker-sim")
    sim_compose_file: str = Field(default="/workspace/docker-compose.yml")
    sim_env_file: str = Field(default="/workspace/.env")
    sim_session_url: str = Field(default="http://127.0.0.1:8091")
    # M1 契约 §5.1.1（P0）：仿真必须与真机隔离。真机默认域 0，仿真默认 146，
    # 由后端显式注入，绝不回退宿主环境变量。
    sim_ros_domain_id: int = Field(default=146)
    sim_dataset_dir: Path = Field(default=Path("/thinker_sim/dataset"))
    train_config_dir: Path = Field(default=Path("/thinker_il/scripts/train/tienkung_dex/configs"))

    log_queue_size: int = Field(default=1000)
    event_queue_size: int = Field(default=256)
    job_poll_interval: float = Field(default=1.0)

    @property
    def profile_dir(self) -> Path:
        return Path(__file__).parent / "robot" / "profiles"

    @property
    def dimension_profiles_dir(self) -> Path:
        """R-003 维度模板目录（契约 §2.2，不复用机器人 profile_dir）。

        容器部署走 config_dir；宿主机直跑（lifespan 会把 /thinker_il/config 建成空目录）
        时回退到 data_dir 同级的 config，保证前端/测试本机联调能读到真实模板。
        """
        primary = self.config_dir / "dimension_profiles"
        if any(primary.glob("*.json")):
            return primary
        fallback = self.data_dir.parent / "config" / "dimension_profiles"
        if any(fallback.glob("*.json")):
            return fallback
        return primary

    @property
    def rme_enabled(self) -> bool:
        return self.robot_transport.lower() == "rme"


def get_settings() -> Settings:
    """读取环境变量并做最小校验，配置错误在启动时暴露。"""
    settings = Settings()
    if settings.robot_transport not in {"rme", "legacy_ros2"}:
        raise RuntimeError(f"不支持的 ROBOT_TRANSPORT: {settings.robot_transport}")
    if settings.execution_target not in {"host", "docker", "board"}:
        raise RuntimeError(f"不支持的 ExecutionTarget: {settings.execution_target}")
    if settings.rme_mode not in {"embedded", "external", "sim"}:
        raise RuntimeError(f"不支持的 RME_MODE: {settings.rme_mode}")
    for path in (settings.data_dir, settings.output_dir, settings.model_dir):
        path.mkdir(parents=True, exist_ok=True)
    return settings


settings = get_settings()
