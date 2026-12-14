# 项目现状与 leLab 差距分析

> 撰写：PM · 日期：2026-12-14 · 用途：需求 R-001 的输入基线 · 依据：实际代码（非仅 CODEBUDDY.md）

## 一、参照物：LeLab 是什么

LeLab 是 Hugging Face 官方的 LeRobot Web GUI（"The official graphical interface for LeRobot"），定位是 **web-native front door to LeRobot**：把命令行流程搬进浏览器，让新手在几分钟内完成从开箱到训练第一个策略。

- **核心流程**：Calibrate → Teleoperate → Record → Browse → Train（实时日志）→ Run inference → Replay → Upload to HF Hub。
- **技术形态**：Vite 前端（:8080）+ uvicorn 后端（:8000），一条命令安装运行；底层 LeRobot，数据集与 checkpoint 走 Hugging Face Hub。
- **细节**：Calibration 页为每个相机保存 rotation（0/90/180/270°），preview、录制、推理都应用该设置；rotation 只作用于新观测，不改动已有录制与 checkpoint。
- **注意**：README 未列出独立的 Evaluate 流程，以 "Run inference" 作为效果验证手段。

## 二、当前项目方案

四层结构：

1. **硬件/仿真层**：`thinker_sim`（Isaac Sim + ROS2-ZMQ 桥）、RME station（真机设备网关，ControlGate/lease/estop）。
2. **算法层**：`thinker_il`（LeRobot 训练/评估/部署脚本，四机型插件）。
3. **服务层**：`thinker_view/backend`（FastAPI，10 个 router 约 60 端点，WS 事件总线，RME 同源反代）。
4. **展示层**：`thinker_view/frontend`（React 18 + TS + Vite + Tailwind + shadcn/ui，8 个页面）。

关键实现与证据：

- 训练命令构造与容器包装：`thinker_view/thinker_view/backend/services/training.py:14-36`
- 训练任务完整生命周期 API（create/list/get/logs/metrics/checkpoints/stop/delete）：`thinker_view/thinker_view/backend/routers/jobs.py:13-59`
- 推理服务 API（start/list/get/logs/stop）：`thinker_view/thinker_view/backend/routers/inference.py:13-42`
- 10 个 router 注册：`thinker_view/thinker_view/backend/app.py:40-49`
- RME 反代、WS 代理、静态前端挂载：`thinker_view/thinker_view/backend/app.py:74-151`
- 录制落盘：`thinker_view/thinker_view/backend/services/rme_recorder.py`；数据集/Hub/仿真 service 均在 `backend/services/` 下。
- 安全边界：ControlGate + RobotLease + estop 始终放行，真机 I/O 统一经 RME。

后端源码（排除 tests）搜索 `TODO|FIXME|NotImplemented|pass|mock|stub|placeholder` 命中 0 处——**后端基本没有桩实现**。

## 三、当前进度：三档清单

### 已 Web 化（真实交互）
- 仿真任务管理：`frontend/src/pages/Simulation.tsx`
- 机器人接入 / 租约 / 状态、录制：`frontend/src/pages/RobotSetup.tsx`、`Workspace.tsx`
- 数据集列表、健康信息、WS 事件流、`/rme/` 同源 iframe 嵌入

### 半 Web 化（后端 API 完整，前端未接）
- **训练**：`jobs` API 完整，但 `frontend/src/pages/Training.tsx:48` 的"启动训练"按钮 `disabled`，标题注明"训练接口接入后启用"；指标曲线是 `initialMetrics` 假数据（`:9-15`）；checkpoint 列表硬编码（`:97`）；"实时日志"是占位文案（`:91`）。
- **部署推理**：`inference` API 完整，但 `frontend/src/pages/Deployment.tsx:54,63` 的 rollout / 常驻推理按钮 `disabled`；策略列表硬编码（`:9-12`）。
- **Hub 上传**：`routers/hub.py` + `services/hub_service.py` 存在，前端无入口。
- **任务日志实时流**：后端 WS 事件总线就绪（`app.py:64-71`），前端未订阅训练/推理日志。

### 未 Web 化（能力缺失或仅 CLI）
- Calibrate 引导流程、相机 rotation 管理
- Teleoperate 实时关节流（目前依赖 RME iframe，非原生集成）
- Browse 逐帧回放 + 关节运动轨迹
- Replay 已录 episode
- **离线评估** `thinker_il/scripts/eval/eval_policy.py`（当前项目相对 leLab 的独有能力，尚未 Web 化）
- 四机型切换与配置选择的统一前端入口

## 四、差距矩阵

| LeLab 能力 | 当前状态 | 差距性质 |
|---|---|---|
| Calibrate 引导 + camera rotation | 无 | 缺失 |
| Teleoperate + live joint streaming | 部分（RME iframe + status WS） | 集成度低 |
| Record → LeRobotDataset | 有（recording router + RmeRecorder） | 已具备 |
| Browse 逐帧 + 关节轨迹 | 部分（datasets API） | UI 缺失 |
| Train + 实时日志 | 后端完整 | **纯前端接线** |
| Run inference | 后端完整 | **纯前端接线** |
| Replay episode | 无 | 缺失 |
| Upload 到 HF Hub | 后端有 | 前端入口缺失 |
| Evaluate | 当前项目有 CLI（leLab 无） | Web 化机会 |
| 多机型支持 | 当前项目有四机型（leLab 无同等能力） | 差异化优势 |

## 五、PM 初步判断

1. **不是从零做**：当前是"后端能力已备、GUI 未接"的半 Web 化状态，改造重点是前端接线与少量新增流程，而非重做后端。
2. **最短闭环**：先把 `jobs` 与 `inference` 两组 API 接到前端，即可打通"选数据集 → 训练 → 看实时日志/曲线 → 选 checkpoint → 部署推理"，这是 leLab 的核心价值，也是最高性价比的第一里程碑。
3. **差异化**：离线评估 Web 化、四机型统一入口是当前项目相对 leLab 的加分项，但应排在主闭环之后。
4. **风险**：真机操作必须保留 ControlGate/lease/estop 安全边界，Web 化不得绕过；每岗 1 人的资源下需严格串行排期，禁止同时铺开多条线。

详细分期方案待需求方确认范围后，由 PM 拆解到 `规划/需求池.md` 与 `工作安排/任务看板.md`。
