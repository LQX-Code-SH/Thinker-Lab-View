# CODEBUDDY.md This file provides guidance to CodeBuddy when working with code in this repository.

## 常用命令

以下均在仓库根目录执行，除非注明 `cd`。环境要求见根 `README.md`：Ubuntu 22.04/24.04、NVIDIA GPU（3090+）、Docker + NVIDIA Container Toolkit、Git LFS、100GB+ 磁盘；仿真与训练默认容器运行。

### 拉取与启动

- `git lfs pull && git submodule update --init` — 拉取 USD/URDF/EXR/PNG 等 LFS 资产并初始化 `thinker_il/lerobot` 与 `thinker_view/RobotMotion-Editor` 两个子模块；跳过会导致仿真加载指针文件失败。
- `cp .env.example .env && mkdir -p certs` — 配置数据/模型/证书挂载路径与串口、相机、GPU；`.env` 不入库。
- `docker compose up -d lab` — 启动常驻 `thinker-lab`（nginx 443 + FastAPI + RME station/GUI），对外只暴露 443。
- `docker compose --profile train up -d train` — 按需启动 LeRobot 训练容器；`--profile sim up -d sim` 启动 Isaac Sim + `rme_sim_bridge` 容器。
- `curl -sk https://127.0.0.1/api/v1/health` — 验证控制台后端；另有 `/rme-station/api/devices`、`https://127.0.0.1/` 健康检查。

### 网页控制台（thinker_view）

- `cd thinker_view && python3 -m venv .venv && .venv/bin/pip install -e . && .venv/bin/thinker-labview --port 8000` — 本地安装后端并启动 FastAPI；CLI 支持 `--host/--port/--reload`。
- `cd thinker_view && .venv/bin/pytest` — 运行后端全部测试（`pyproject.toml` 的 `testpaths` 为 `thinker_view/backend/tests`）；安装测试依赖用 `.venv/bin/pip install -e '.[test]'`。
- `cd thinker_view && .venv/bin/pytest thinker_view/backend/tests/test_control_gate.py::test_xxx -q` — 运行单个测试（替换 `test_xxx` 为实际用例名）。
- `cd thinker_view/frontend && npm ci && npm run dev` — 启动 Vite 前端（默认 5173）；`npm run build` 执行 `tsc -b && vite build` 输出到 `frontend/dist`，后端会自动挂载；`npm run test` 运行 Vitest（目前无用例）。前端无 lint 脚本。
- `cd thinker_view/RobotMotion-Editor && pnpm install && pnpm run dev` — 启动只读子模块 RME GUI（3000）；`pnpm test` 或 `node --test tests/robot/robot-sync.test.js` 运行其 Node 测试；`cd bridge && npm install && npm run station -- --host 0.0.0.0` 启动 station（8090）。

### 仿真（thinker_sim）

- `cd thinker_sim/docker && bash run.sh build && bash run.sh start && bash run.sh init && bash run.sh check` — 构建/启动/初始化/检查 Isaac Sim 容器；另有 `stop|restart|bash|rm|bridge-start|bridge-stop`。
- `UBT_SIM_TASK=UBTSim-WalkerS2-PickPart-v0 bash /thinker_sim/scripts/start_sim.sh` — 容器内统一仿真入口，按任务名推断机型并自动拉起 ROS2-ZMQ 桥；默认任务 `UBTSim-TienkungPro-Parlor-v0`，支持 `UBT_SIM_NUM_ENVS`、`UBT_SIM_NO_BRIDGE=1`、`UBT_SIM_LOAD_ONLY=1`。
- `bash run.sh bridge-start` — 单独启动 ROS2-ZMQ 桥（`UBT_SIM_ROBOT=walker_c1` 切换 C1 桥）；`ROS_DOMAIN_ID=0|146` 控制与真机同域或隔离仿真。
- `/usr/bin/python3 /thinker_sim/teleoperation/control/walker_s2/pick_part.py --save --reset-scene --robot-init` — 遥操作采集示例，产物落在 `dataset/<robot>/<timestamp>/trajectory.hdf5`（约 15Hz）；各机型另有 `save_data.sh` 与 `reset.py`。

### 模仿学习（thinker_il）

- `cd thinker_il/docker && bash run.sh build && bash run.sh start && bash run.sh bash` — 构建/启动训练容器并进入 shell；后续训练/评估/部署命令在容器内执行。
- `cd thinker_il/scripts/convert/common && python hf_manager.py pull <数据集仓库名>` — 从 HF Hub 拉取数据集（可设 `HF_ENDPOINT=https://hf-mirror.com`）；机型转换在各机型目录执行 `bash convert.sh`（支持 `CONFIG=...` 覆盖）。
- `HF_HUB_OFFLINE=1 /lerobot/.venv/bin/lerobot-train --config_path=/thinker_il/scripts/train/walker_s2/configs/train_config_walker_s2_sim_act_10_2RGB.json` — 训练入口；便捷封装 `bash /thinker_il/scripts/train/walker_s2/train.sh` 支持 `CONFIG/STEPS/OUTPUT_DIR/BATCH_SIZE` 覆盖。
- `python /thinker_il/scripts/eval/eval_policy.py --policy-path <checkpoint> --dataset-path <dataset> --episodes 5 --inference-freq 15 --plot --output <results.json>` — 离线评估（按数据集 `action.names` 计算 MSE）。
- `bash /thinker_il/scripts/deploy/walker_s2/rollout.sh` — 部署/回放；常驻推理服务用 `inference_server.sh` 与 `inference_client.sh status|start|stop|home|shutdown|watch`；RME 桥干跑用 `python3 /thinker_il/robot_bridge_rme/rme_bridge.py --config <config> --dry-run`。
- `cd thinker_il/lerobot && uv sync --locked --extra test --extra dev` — 安装 vendored LeRobot 开发依赖（Python 3.12+）；优先用 `uv run` 而非裸 `python/pip` 执行 Python 命令。

### lerobot 子模块的测试与检查

- `cd thinker_il/lerobot && uv run pytest tests -svv --maxfail=10` — 运行 LeRobot 全部单测；单测示例 `uv run pytest tests/datasets/test_datasets.py::<test_name> -svv`；视频解码测试需 ffmpeg。
- `cd thinker_il/lerobot && DEVICE=cuda make test-end-to-end` — 运行 ACT/Diffusion/TDMPC/SmolVLA 等端到端训练-评估测试（Makefile 目标 `test-act-ete-*`）。
- `cd thinker_il/lerobot && pre-commit run --all-files` — lint/format（ruff、typos、bandit），工具配置在 `pyproject.toml`；`make build-user` / `make build-internal` 构建 Docker 镜像。

## 架构

仓库是四机型（TienKung Pro、Walker S2 EDU、TienKung Dex、Walker C1 EDU）的模仿学习工具链，由三个相互衔接的子项目构成，根 `README.md` 给出整体数据流：仿真/真机采集 → HDF5 → LeRobot 数据集 → 训练 → 离线评估 → 仿真与真机部署。`thinker_view` 控制台把这条链路以网页形式串起来。

**thinker_sim（Isaac Sim 仿真平台）**：基于 Isaac Sim + Isaac Lab（Docker 基础镜像 `isaac-lab:2.2.0`；README 写 5.0/2.2，`source/pyproject.toml` 元数据写 5.1/2.3，以镜像与实际命令为准）。任务由 `config/<机型>/*.yaml` 定义，`UBT_SIM_TASK` 选择任务，Python 任务类自动加载 `assets/` 中的场景、机器人、相机与仿真参数。核心代码在 `source/ubt_sim/`（环境、设备、MDP、工具）。运行链是三进程：Isaac Sim（Python 3.11）→ ZMQ → ROS2-ZMQ Bridge（Python 3.10）→ ROS2 遥操作/采集脚本；`scripts/start_sim.sh` 按任务名推断机型、source ROS2 Humble、设置 `ROS_DOMAIN_ID` 并在后台拉起对应桥，最终调用 `scripts/sim_runner.py`。`teleoperation/` 包含各机型控制器、键盘遥操作、reset、图像与数据采集脚本；产物为 `dataset/<robot>/<timestamp>/trajectory.hdf5`。注意 C1 与 S2 共用 ZMQ 端口 5655-5658，不能同时运行。

**thinker_il（模仿学习平台）**：脚本族按阶段和机型组织——`scripts/convert/`（HDF5→LeRobot，通用转换器 `common/convert_to_lerobot.py` 与 HF 管理 `hf_manager.py` 由各机型 `convert.sh` 调用）、`scripts/train/`（draccus JSON 配置 + `lerobot-train`）、`scripts/eval/`（通用 `eval_policy.py`）、`scripts/deploy/`（各机型 `rollout.sh`、`inference_server.py`、`inference_client.sh`）。四个机型目录提供 LeRobot 机器人插件；`robot_bridge_rme/` 是 LeRobot 与 RobotMotion-Editor 的轻量桥，真机控制改走 RME，旧 Bridge2 仅在 `ROBOT_TRANSPORT=legacy_ros2` 回滚。`thinker_il/lerobot/` 为 vendored 子模块（分支 `tienkung-patches`）：`src/lerobot/scripts/` 是 CLI 入口，`configs/` 用 draccus dataclass + `ChoiceRegistry`/`@register_subclass`，`policies/` 各策略继承 `PreTrainedPolicy`，`processor/` 是可组合步骤链，`datasets/` 实现 episode 感知采样与视频解码，`envs/`、`robots/`、`motors/`、`cameras/`、`teleoperators/` 为硬件抽象。子模块内 `AGENTS.md` 约定：strict mypy 仅覆盖 envs/configs/optim/model/cameras/motors/transport，改动这些模块需补类型注解；可选依赖必须 guard 或 lazy import。其 `AGENT_GUIDE.md` 规定面向用户的命令建议前须先询问目标、硬件、训练机器、经验、数据集和当前需求；`AI_POLICY.md` 要求 PR 披露重要 AI 辅助并由提交者验证 AI 生成代码。

**thinker_view（网页控制台）**：三容器部署（`docker-compose.yml`，均 host 网络）：`thinker-lab` 常驻，内含 nginx(443) + FastAPI(8000) + RME station(8090) + RME GUI 静态文件，由 supervisor 管理；`thinker-train` 与 `thinker-sim` 为按需 profile 容器。`docker/` 存放镜像构建与 nginx/supervisor 配置。后端包是 `thinker_view/thinker_view/backend/`（注意双层目录）：`app.py` 用 FastAPI lifespan 注入事件总线，挂载 `/api/v1` 下的 health、system、rme、datasets、jobs、hub、recording、robot_configs、inference、simulation 路由，并反代 `/rme/`、`/rme-station/`、`/ws` 与前端静态资源；WebSocket 事件总线对关节状态采用 latest-wins，任务日志为有界队列。配置用 pydantic-settings 读取 `LABVIEW_*` 变量（`config.py`），关键运行开关为 `ROBOT_TRANSPORT=rme`、`EXECUTION_TARGET`、`RME_MODE` 与四机型 profile（`backend/robot/profiles/`）。前端是 React 18 + TypeScript + Vite + Tailwind + shadcn/ui，API 层 `frontend/src/lib/apiClient.ts` 封装 fetch 与 WS 订阅，服务端状态用 react-query，页面包括 Home/Workspace/Datasets/Training/Deployment/Simulation/RobotSetup/Settings。

**与 RME 的边界**（`thinker_view/docs/architecture.md`、`rme-integration.md`）：RME 是硬件驱动/设备网关层，其 GUI 通过 `/rme/` 同源反代嵌入 iframe，LabView 不修改 RME 源码。状态流为 station `GET /api/devices` + `WS /ws?...channel=status|camera` → `rme_client` 解析 `jointStates`/`camera_frame.data` → `/api/v1/rme/status` + WS → 前端；控制流为前端/iframe 消息 → 应用层 `ControlGate` → `RobotLease.gate_allowed` → station → 真机 `dex_bridge`，`estop` 始终放行，桥接层 `gate_patch.py` 为第二道防线。录制由 `RmeRecorder` 按 LeRobot v3 单文件 parquet 布局落盘，action 优先取 `joint_targets`/`action_echo`，失败降级 `state_delta`。仿真侧 `rme_sim_bridge` 模拟同一北向接口（UDP beacon + WS 8081-8083）；Dex/S2 已部分迁移，C1/Pro 仍走 legacy ROS2-ZMQ。

**子模块与资产**：`.gitmodules` 声明 `thinker_il/lerobot` 与 `thinker_view/RobotMotion-Editor`（Three.js 动作编辑器，含 `bridge/` station 与 `dex_bridge.py`、四机型 URDF/USD、打包与 Node 测试）。根 `.gitattributes` 把 `*.usd/*.usda/*.usdc/*.urdf/*.stl/*.exr/*.png/*.whl` 纳入 Git LFS，新克隆必须先 `git lfs pull`。根 `.gitignore` 忽略数据、模型、证书、`.env` 与 `.codebuddy/*`，不要把这些产物提交。仓库根无 Makefile/CI，测试与 lint 入口分散在 `thinker_view`（pytest）、`thinker_view/frontend`（Vitest）和 `thinker_il/lerobot`（pytest + pre-commit）中。
