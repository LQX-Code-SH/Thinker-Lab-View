# Thinker-IL-LabView 实施计划

> 状态：核心阶段与训练→部署闭环已完成（截至 2026-12-10）
> 分支：`Thinker_IL_LabView`
> 仓库：`/home/qingxiangliu/work/Thinker-Lab-View`（独立项目）

## 1. 目标与边界

将 Thinker-IL-LabView 建设为面向四款 Thinker 机器人与模仿学习全流程的一站式网页控制台。覆盖机器人工作台、LeRobot v3 数据集浏览、训练配置与监控、checkpoint 管理、一键推理部署、Hub 上传、校准与配置。

**关键边界：**
- 真机遥操作复用 RobotMotion-Editor GUI 与控制逻辑，LabView 不重写第二套遥操作系统
- 真机控制统一走 RME station → bridge → dex_bridge → UDP，不再走原 ROS2 DDS Bridge2
- 仿真短期保留 legacy ROS2-ZMQ，同时提供 RME-compatible bridge 让仿真"伪装"为真机
- RME 是真机控制状态唯一真相源，LabView 只做只读状态同步、租约互斥、录制接入与部署闭环
- 四机型全部纳入 profile 与 dry-run，真机联调按成熟度分批推进
- 容器优先 + 最小宿主驱动层：重依赖固化在容器，宿主机只装 Docker、驱动、udev、证书
- `thinker_il` / `thinker_sim`（原 `ubt_IL` / `ubt_sim`）为本仓库主线资源；后续改动只提交到 Thinker-Lab-View，不再同步回旧项目
- RobotMotion-Editor 作为 `thinker_view/RobotMotion-Editor` 子模块只读复用，不修改其源码

## 2. 最终架构（三容器）

| 容器 | 镜像 | 作用 | 启动 |
| --- | --- | --- | --- |
| `thinker-lab` | `thinker-lab:latest` | 常驻：nginx 443 + FastAPI + RME station + RME GUI | `docker compose up -d lab` |
| `thinker-train` | `thinker-train:latest` | 按需：LeRobot 训练，只挂 dataset/output/model | `docker compose --profile train up -d train` |
| `thinker-sim` | `thinker-sim:latest` | 按需：Isaac Sim + rme_sim_bridge | `docker compose --profile sim up -d sim` |

真机 `dex_bridge`（ROS2/SDK/串口/相机）原生运行在工控机，不是容器；LabView 经 station 代理连接。

**多阶段构建说明：**
- `thinker-lab`：node:20-alpine 构建 RME GUI → python:3.11-slim 安装依赖 → 最终镜像合并 nginx + supervisor + Python + Node + 静态文件（约 2GB）
- `thinker-train`：基于 `lerobot-gpu:latest`（约 20GB）
- `thinker-sim`：基于 `isaac-lab:2.2.0`（约 30GB），镜像内固化 `ubt_sim` Python 包、Dex 消息包、pyzmq

**网络安全：**
- 内部服务绑定 127.0.0.1：app 8000、station 8090、RME GUI 静态、bridge 8081/8082/8083
- ingress 独占 443（HTTPS/WSS），对外不暴露内部端口
- RME station 使用 beacon 旁听端口 45679 避免与 bridge 45678 冲突

## 3. 核心模块实现

### 3.1 后端（`thinker_view/thinker_view/backend/`）
- FastAPI app + `/api/v1` 接口，静态前端挂载，RME 同源代理
- `schemas.py`：Pydantic 请求/响应模型（含 `RobotProfile.rme_device_id`、`LeaseInfo.gate_allowed`）
- `event_bus.py`：WebSocket 广播，关节数据 latest-wins，任务事件有界队列
- routers：health / rme / datasets / jobs / inference / recording / calibration / hub / system
- services：dataset_service / episode_media / job_registry / training / inference_service / hub_service / profile_service / rme_recorder / action_capture
- robot：adapter / lease / control_gate / rme_device / rme_client / rme_process / safety / recorder / teleop
- 四机型 profile：`walker_s2.json` / `walker_c1.json` / `tienkung_pro.json` / `tienkung_dex.json`（13 维关节名已对齐 RME SDK 名）

### 3.2 前端（`thinker_view/frontend/`）
- React 18 + TypeScript 5 + Vite 5 + Tailwind 3.4.17 + shadcn/ui + Recharts
- 五大页面：工作台 / 数据集 / 训练中心 / 部署推理 / 设置
- 工作台内嵌 `/rme/` iframe，source-of-truth 为后端解析的 RME 状态（不依赖 `postMessage`）
- 固定顶栏/底栏，深色玻璃控制台风格，每个源文件 ≤300 行

### 3.3 RME 协议集成（按真实源码对账）
- 消息为顶层扁平 JSON（无 `version`/`owner`/`payload` 包裹）
- `joint_targets` 的键是 `targets`，状态关节键是 `jointStates`
- station `/ws?device=&channel=control|status|camera`
- 相机帧：`camera_frame.data` 为 base64 JPEG
- `set_model` 不存在；`estop` 独立类型且始终放行
- 双层 ControlGate：应用层 `/api/v1/rme/control` + 桥接层补丁（真机需刷入工控机）

### 3.4 RME 仿真桥接（`thinker_sim/teleoperation/bridges/rme/rme_sim_bridge.py`）
- 对外模拟真机 dex_bridge：UDP 45678 beacon + WS 8081/8082/8083
- 内部复用现有 ZMQ 端口（Dex: 5755 cmd / 5756 status / 5757 image / 5758 jpeg）
- `SimGate` 校验 LabView 租约（`gate_allowed`），estop 始终放行
- 支持 Dex BrainCo 13D，通过 station 可被发现并控制

### 3.5 录制与训练
- `RmeRecorder`：状态来自 RME status，图像来自 camera channel，action 优先捕获 `joint_targets`，失败降级 `state_delta` 并写 warning
- LeRobot v3 单文件布局：`meta/info.json` + `data/chunk-000/file-000.parquet`
- `ContainerJobRunner`：`docker exec` 调用 LeRobot 训练；训练使用项目 `scripts/train/tienkung_dex/train.sh` + 机型配置 JSON

## 4. 四机型支持矩阵

| 机型 | profile | action 维度 | 手型 | 成熟度 |
| --- | --- | --- | --- | --- |
| Walker S2 | `walker_s2.json` | 31 / 19 / 10 | V4 7-DOF | 首个端到端验证机型 |
| TienKung Dex | `tienkung_dex.json` | 13 | BrainCo 6 / Inspire | 13D BrainCo 数据集主线，仿真已验证 |
| Walker C1 | `walker_c1.json` | 26 / 13 | C1 6 通道 | dry-run / sdk_pending |
| TienKung Pro | `tienkung_pro.json` | 26 / 13 | Inspire 6 | dry_run |

## 5. 实施 todo 与完成状态

| # | 任务 | 状态 |
| --- | --- | --- |
| 1 | 复核控制/训练/部署入口与 RME 可复用点 | 完成 |
| 2 | 搭建 LabView 前后端基础骨架 | 完成 |
| 3 | 实现 Compose 多容器部署体系 | 完成（最终为三容器） |
| 4 | 实现 RME 内嵌租约与 ControlGate | 完成 |
| 5 | 实现数据浏览、容器训练与 Hub 上传 | 完成 |
| 6 | 实现 RME 录制与策略部署设备 | 完成 |
| 7 | 迁移四机型 profile 与部署脚本 | 完成 |
| 8 | 容器化联调验收与文档回归 | 完成 |
| 9 | 按真实 RME 源码对账协议并修正 | 完成 |
| 10 | 仿真 RME bridge（Dex）实现与容器化 | 完成 |
| 11 | 容器化端到端联调（设备发现/控制/录制/训练） | 完成 |
| 12 | 训练→部署闭环（checkpoint rollout） | 完成 |
| 13 | 扩展仿真 bridge 到 Walker S2 | 完成（17D body + gripper） |
| 14 | HTTPS/WSS 彻底改造（RME 前端 ws→wss） | 待评估（需改 RME 构建产物） |
| 15 | 真机端到端联调（设备就位后） | 待做 |

## 6. 验收记录（2026-12-09 ~ 2026-12-10）

- 后端 22 项测试全部通过
- `docker compose config` 通过；`thinker-lab` 容器内 nginx/FastAPI/station 三进程 RUNNING
- 443 API/前端/`/rme/`/`/rme-station/` 反代均返回 200
- station 通过旁听端口发现 `sim-tienkung-dex`；WSS 控制下发 `joint_targets` ACK accepted=True；状态回读 25 关节真实位置
- 录制闭环：3 帧录制 `action_source=capture`，`info.json` v3.0，parquet 13 维 state/action
- 训练闭环：用真机 BrainCo 13D 配置跑 2 步 LeRobot 训练，checkpoint 完整落盘
- 仿真容器：Isaac Sim 场景加载成功，机器人显示，ZMQ 5756 发布 53 关节状态
- 2026-12-10 全量回归：`thinker-lab`/`thinker-train`/`thinker-sim` 三镜像重建成功，apt/apk/npm/pip 均走国内镜像；前端 `npm ci && npm run build` 通过
- 回归修复：`ws`/`ssh2` bridge 依赖、Pillow、uvloop 子进程参数、docker CLI、JPEG 12 字节头剥离、`joint_config`/相机参数传递
- 训练→部署闭环：ACT checkpoint 经 `/api/v1/inference/start` 在仿真执行 5 秒/10fps，`RmeRobotDevice` 与 Bridge2 正常，策略动作下发及回位均完成；`scripts/deploy/common/rollout_smoke.sh` 冒烟 PASS
- 南向统一基础：`RobotTransport` 协议与 `StationTransport` 已抽象，`rme_bridge.py` 实现 ZMQ 5559/5560 ↔ station WS 双向转发，rollout 与 RME 共用 station 北向；`joint_map` 将 LeRobot 关节名转为 RME SDK 名，状态回读不再超时
- `robot_bridge_rme/tests/test_transport.py`：6 项协议、映射、工厂与设备别名单测通过；`station` / `isaac` / `ros2` 三种 transport 均可由 `make_transport()` 构造，rollout 冒烟在工厂化后再次 PASS
- Walker S2 仿真 bridge 基础接入：`joint_map_walker_s2.yaml` 覆盖 17D body 与 gripper 命令格式，`start_sim.sh`/`start_rme_bridge.sh` 增加 S2 分支；S2 dry-run 就绪，Dex rollout 回归 PASS；31D V4 手指仍待仿真侧扩展
- 静态复查：LFS 无待推送对象、子模块干净、Markdown 本地链接 0 断链、`git diff --check` 通过

## 7. 后续计划

1. **南向执行层统一（具体 transport 已实现）**：`station` / `isaac` / `ros2` 三种 transport 与设备别名已落地，默认 `station` 已在仿真 rollout 验证；后续把 `isaac`/`ros2` 接入各自 bridge 主循环，并在真机与 Walker S2 上验证
2. **S2 31D V4 手仿真**：17D body + gripper 已接入，后续扩展 S2 仿真 USD/action_process 以支持 V4 手指并验证 31D rollout
3. **wss 改造**：与"不修改 RME 源码"约束冲突，需决策是否接受改构建产物
4. **真机联调**：按 S2 → Dex → C1 → Pro 成熟度推进

## 8. 接口版本约定

- WebGUI 内部接口统一 `/api/v1`，不与 Step0 ROS2 interfaces 契约混淆
- RME 协议变更需同步更新 `thinker_view/docs/rme-integration.md` 与前端类型定义
- API 升版需更新 README 变更登记
