"""仿真容器与场景会话管理。

容器由 docker 管理；场景通过容器内 sim_session_manager 启停。
旧容器未提供会话接口时，保留 docker start/stop 兼容路径。
"""

from __future__ import annotations

import asyncio
import os
import re
import tempfile
from pathlib import Path
from typing import Any

import httpx

from thinker_view.backend.config import settings
from thinker_view.backend.schemas import SimulationOption, SimulationStatus

SCENES: list[SimulationOption] = [
    SimulationOption(
        task="UBTSim-TienkungPro-Parlor-v0",
        scene_label="客厅抓苹果",
        robot_id="tienkung_pro",
        robot_label="TienKung Pro",
        description="天工行者无疆，客厅抓苹果遥操作与数据采集。",
    ),
    SimulationOption(
        task="UBTSim-TienkungDex-Parlor-v0",
        scene_label="客厅遥操作（Inspire）",
        robot_id="tienkung_dex",
        robot_label="TienKung Dex",
        description="Dex 双臂 Inspire 手，客厅遥操作场景。",
        hand_type="inspire",
    ),
    SimulationOption(
        task="UBTSim-TienkungDex-Brainco-Parlor-v0",
        scene_label="客厅遥操作（BrainCo）",
        robot_id="tienkung_dex",
        robot_label="TienKung Dex",
        description="Dex 单臂 BrainCo 手，13D 数据集主线场景。",
        hand_type="brainco_6",
    ),
    SimulationOption(
        task="UBTSim-WalkerS2-PartSorting-v0",
        scene_label="零件分拣",
        robot_id="walker_s2",
        robot_label="Walker S2",
        description="四零件分拣，RME-compatible bridge 默认验证场景。",
    ),
    SimulationOption(
        task="UBTSim-WalkerS2-PickPart-v0",
        scene_label="单零件抓取",
        robot_id="walker_s2",
        robot_label="Walker S2",
        description="桌面单零件抓取，用于 pick_part 采集流程。",
    ),
    SimulationOption(
        task="UBTSim-WalkerC1-Parlor-v0",
        scene_label="客厅抓放",
        robot_id="walker_c1",
        robot_label="Walker C1",
        description="在线 IK 抓苹果放盘子场景。",
    ),
]

SCENE_BY_TASK = {option.task: option for option in SCENES}


class SimulationService:
    def __init__(self) -> None:
        self._name = settings.sim_container

    @staticmethod
    async def _run(argv: list[str], cwd: str | None = None) -> tuple[int, str]:
        try:
            process = await asyncio.create_subprocess_exec(
                *argv,
                cwd=cwd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
        except OSError as exc:
            return 127, str(exc)
        stdout, _ = await process.communicate()
        output = stdout.decode("utf-8", "replace") if stdout else ""
        return process.returncode or 0, output.strip()

    @staticmethod
    def _session_url(path: str) -> str:
        return f"{settings.sim_session_url.rstrip('/')}{path}"

    async def _session_get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                response = await client.get(self._session_url(path), params=params)
                response.raise_for_status()
                data = response.json()
                return data if isinstance(data, dict) else None
        except (httpx.HTTPError, ValueError):
            return None

    async def _session_post(self, path: str, payload: dict[str, Any]) -> tuple[bool, str]:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(self._session_url(path), json=payload)
                data = response.json() if response.content else {}
                if isinstance(data, dict):
                    return response.status_code < 400, str(data.get("message") or data.get("detail") or "")
                return response.status_code < 400, ""
        except (httpx.HTTPError, ValueError) as exc:
            return False, f"会话接口不可达: {exc}"

    async def _wait_session(self, timeout: float = 8.0) -> bool:
        deadline = asyncio.get_running_loop().time() + timeout
        while asyncio.get_running_loop().time() < deadline:
            if await self._session_get("/health") is not None:
                return True
            await asyncio.sleep(0.4)
        return False

    def options(self) -> list[SimulationOption]:
        return SCENES

    @staticmethod
    def _scene_for_task(task: str) -> SimulationOption | None:
        return SCENE_BY_TASK.get(task)

    async def _task_from_process(self) -> str:
        """容器 env 无 UBT_SIM_TASK 时，从 sim_runner 命令行解析 `--task <name>`。"""
        code, out = await self._run([
            "docker", "exec", self._name, "bash", "-c",
            "ps -eo args 2>/dev/null | grep '[s]im_runner.py' | head -1",
        ])
        if code != 0 or not out:
            return ""
        match = re.search(r"--task\s+(\S+)", out)
        return match.group(1) if match else ""

    async def _container_env(self) -> dict[str, str]:
        code, output = await self._run([
            "docker", "inspect",
            "--format", "{{range .Config.Env}}{{println .}}{{end}}",
            self._name,
        ])
        if code != 0:
            return {}
        env: dict[str, str] = {}
        for line in output.splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                env[key] = value
        return env

    async def status(self) -> SimulationStatus:
        expected = settings.sim_ros_domain_id
        code, output = await self._run([
            "docker", "ps", "-a",
            "--filter", f"name=^/{self._name}$",
            "--format", "{{.Names}}\t{{.Status}}\t{{.Image}}",
        ])
        if code != 0:
            return SimulationStatus(
                name=self._name, exists=False, running=False, status="unknown",
                detail=output, expected_ros_domain_id=expected,
            )
        lines = [line for line in output.splitlines() if line.strip()]
        if not lines:
            return SimulationStatus(
                name=self._name, exists=False, running=False, status="not_created",
                expected_ros_domain_id=expected,
            )

        parts = lines[0].split("\t")
        status_text = parts[1] if len(parts) > 1 else "unknown"
        image = parts[2] if len(parts) > 2 else ""
        container_running = status_text.startswith("Up ")
        env = await self._container_env()

        # 契约 §5.1.1：从容器 env 读实际域值，读不到记 -1（未知），不猜 0。
        raw_domain = env.get("ROS_DOMAIN_ID", "").strip()
        ros_domain_id = int(raw_domain) if raw_domain.lstrip("-").isdigit() else -1
        domain_isolated = container_running and ros_domain_id == expected

        session = await self._session_get("/status") if container_running else None
        if session is not None:
            session_running = bool(session.get("running"))
            task = session.get("task", "") if session_running else ""
            detail = str(session.get("message", ""))
        else:
            session_running = container_running
            task = env.get("UBT_SIM_TASK", "")
            # 容器 env 通常没有 UBT_SIM_TASK（run.sh start 不注入），再从 sim_runner
            # 命令行取 --task，否则 status 的 task/scene_label/robot_id 会是空串。
            if not task and container_running:
                task = await self._task_from_process()
            detail = "会话接口不可用，使用容器环境变量回退"

        if container_running and not domain_isolated:
            detail = (
                f"{detail}；ROS 域隔离未生效（当前 {ros_domain_id}，要求 {expected}）"
            ).strip("；")

        scene = self._scene_for_task(task)
        return SimulationStatus(
            name=self._name,
            exists=True,
            running=container_running,
            scene_running=container_running and session_running,
            status=status_text,
            image=image,
            task=task,
            scene_label=scene.scene_label if scene else "",
            robot_id=scene.robot_id if scene else "",
            robot_label=scene.robot_label if scene else "",
            transport=env.get("UBT_SIM_TRANSPORT", ""),
            detail=detail,
            ros_domain_id=ros_domain_id,
            expected_ros_domain_id=expected,
            domain_isolated=domain_isolated,
        )

    async def _compose_up(self, scene: str) -> tuple[bool, str, str]:
        compose_file = Path(settings.sim_compose_file)
        env_file = Path(settings.sim_env_file)
        if not compose_file.exists():
            return False, "compose-up", f"compose 文件不可用: {compose_file}"

        lines: list[str] = []
        if env_file.exists():
            for line in env_file.read_text(encoding="utf-8").splitlines():
                if line.startswith(("UBT_SIM_TASK=", "UBT_SIM_TRANSPORT=", "ROS_DOMAIN_ID=")):
                    continue
                lines.append(line)
        lines.extend([
            f"UBT_SIM_TASK={scene}",
            "UBT_SIM_TRANSPORT=rme",
            # 契约 §5.1.1（P0 门禁）：域由后端决定，不继承宿主 .env，绝不回退到真机域 0。
            f"ROS_DOMAIN_ID={settings.sim_ros_domain_id}",
        ])

        handle = tempfile.NamedTemporaryFile(
            mode="w", suffix=".env", prefix="thinker-sim-", delete=False, encoding="utf-8"
        )
        try:
            handle.write("\n".join(lines) + "\n")
            handle.close()
            argv = [
                "docker", "compose",
                "-f", str(compose_file),
                "--env-file", handle.name,
                "--profile", "sim",
                "up", "-d", "--force-recreate", "sim",
            ]
            code, output = await self._run(argv, cwd=str(compose_file.parent))
            return code == 0, "compose-up", output or f"已启动场景 {scene}"
        finally:
            try:
                os.unlink(handle.name)
            except OSError:
                pass

    async def start(self, scene: str | None = None) -> tuple[bool, str, str]:
        if scene is not None and scene not in SCENE_BY_TASK:
            return False, "validate", f"未知仿真场景: {scene}"
        current = await self.status()

        # 契约 §5.1.1（P0）：容器已存在但域值不对时一律拒绝启动，
        # 不做隐式重建；修复走 POST /simulation/container/recreate。
        if current.exists and not current.ros_domain_id == current.expected_ros_domain_id:
            return False, "domain-guard", (
                f"仿真域隔离未生效（当前 {current.ros_domain_id}，要求 {current.expected_ros_domain_id}），"
                "拒绝启动以免下发到真机同域；请先调用 POST /simulation/container/recreate 重建容器"
            )

        if not current.exists:
            target = scene or (SCENES[0].task if not current.task else current.task)
            ok, action, output = await self._compose_up(target)
            if not ok:
                return ok, action, output
            await self._wait_session()
        elif not current.running:
            code, output = await self._run(["docker", "start", self._name])
            if code != 0:
                return False, "container-start", output
            await self._wait_session()

        if await self._session_get("/health") is not None:
            target_scene = scene or current.task or SCENES[0].task
            ok, message = await self._session_post("/start", {"task": target_scene})
            return ok, "scene-start", message or f"已启动场景 {target_scene}"

        # 兼容旧容器：没有会话接口时仍通过重建容器切换场景
        target = scene or current.task or SCENES[0].task
        return await self._compose_up(target)

    async def stop(self) -> tuple[bool, str, str]:
        if await self._session_get("/health") is not None:
            ok, message = await self._session_post("/stop", {})
            return ok, "scene-stop", message or "场景已停止"
        code, output = await self._run(["docker", "stop", self._name])
        return code == 0, "scene-stop-fallback", output or "docker stop completed"

    async def start_container(self) -> tuple[bool, str, str]:
        current = await self.status()
        if not current.exists:
            return False, "container-start", "仿真容器尚未创建，请先在启动配置中选择场景并启动"
        code, output = await self._run(["docker", "start", self._name])
        return code == 0, "container-start", output or "docker start completed"

    async def restart_container(self) -> tuple[bool, str, str]:
        current = await self.status()
        if not current.exists:
            return False, "container-restart", "仿真容器尚未创建，无法重启"
        stopped, stop_action, stop_output = await self.stop()
        if not stopped:
            return False, stop_action, stop_output
        code, output = await self._run(["docker", "start", self._name])
        return code == 0, "container-restart", output or "docker restart completed"

    async def recreate_container(self) -> tuple[bool, str, str]:
        """强制重建容器，用于修复不可热改的 env（如 ROS_DOMAIN_ID）。

        `docker start` 无法改写已存在容器的环境变量，只有 `compose up --force-recreate`
        才能把域值纠正为 settings.sim_ros_domain_id。
        """
        current = await self.status()
        target = current.task or SCENES[0].task
        ok, action, output = await self._compose_up(target)
        if not ok:
            return ok, action, output
        await self._wait_session()
        after = await self.status()
        if not after.domain_isolated:
            return False, "container-recreate", (
                f"容器已重建但域隔离仍未生效（当前 {after.ros_domain_id}，"
                f"要求 {after.expected_ros_domain_id}）：{output}"
            )
        return True, "container-recreate", (
            f"已按 {target} 重建，ROS_DOMAIN_ID={after.ros_domain_id}"
        )

    async def logs(self, tail: int = 200) -> tuple[bool, str]:
        session_logs = await self._session_get("/logs", params={"tail": tail})
        if session_logs is not None:
            return True, str(session_logs.get("logs", ""))
        code, output = await self._run(["docker", "logs", "--tail", str(tail), self._name])
        return code == 0, output


simulation_service = SimulationService()
