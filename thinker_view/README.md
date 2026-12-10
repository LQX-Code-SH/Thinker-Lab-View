# Thinker-IL-LabView

面向四款 Thinker 机器人与模仿学习全流程的一站式网页控制台。真机遥操作复用 RobotMotion-Editor 的 GUI 与控制逻辑，LabView 只负责状态同步、租约互斥、录制接入和训练部署闭环。

## 本地启动

```bash
cd thinker_view
python3 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/thinker-labview --port 8000
```

前端开发：

```bash
cd frontend
npm install
npm run dev
```

前端生产构建：

```bash
cd frontend
npm run build
```

构建产物位于 `frontend/dist`，后端启动时会自动挂载。

## 关键环境变量

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `LABVIEW_DATA_DIR` | `/thinker_il/dataset` | LeRobot v3 数据集根目录 |
| `LABVIEW_MODEL_DIR` | `/thinker_il/model` | checkpoint 输出目录 |
| `LABVIEW_RME_ROOT` | `/opt/RobotMotion-Editor` | RME 安装根目录 |
| `LABVIEW_ROBOT_TRANSPORT` | `rme` | `rme` 或 `legacy_ros2` |
| `LABVIEW_EXECUTION_TARGET` | `docker` | `host`、`docker` 或 `board` |
| `LABVIEW_RME_GUI_URL` | `http://127.0.0.1:3000` | RME 前端上游 |
| `LABVIEW_RME_STATION_URL` | `http://127.0.0.1:8090` | RME station 上游 |

## 集成边界

- RME GUI 通过 `/rme/` 同源反代嵌入工作台，不修改 RME 源码。
- LabView 后端只读解析 station devices、status、camera 和 UDP beacon；`postMessage` 仅作可选增强。
- 控制类消息必须经 `ControlGate` 校验 `RobotLease`，`estop` 始终放行。
- 仿真保留 legacy ROS2-ZMQ，真机不再走旧 Bridge2。

## 文档

- [实施计划与进度](docs/implementation-plan.md)
- [快速开始](docs/quickstart.md)
- [架构与 RME 集成边界](docs/architecture.md)
- [四机型支持矩阵](docs/robot-matrix.md)
- [文档索引](docs/index.md)

## 当前状态

核心阶段与训练→部署闭环已完成（2026-12-10）：后端 22 项测试通过，三容器 Compose 联调与全量重建通过，RME station/ControlGate、数据集浏览、训练、录制与部署接口均已接入并完成验收；checkpoint rollout 已在仿真中跑通。剩余南向执行层统一、Walker S2 仿真 bridge、真机端到端联调待做。
