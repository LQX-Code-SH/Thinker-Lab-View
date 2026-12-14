# M1：TienKung Dex 仿真全流程方案

> 撰写：PM · 日期：2026-12-14 · 对应需求 R-001 / 里程碑 M1
> **重要（PM 2026-12-14 裁定）**：本文档下方的"任务与验收标准"为早期编号，**任务定义以 `工作安排/任务看板.md` 为准**，旧编号作废。各岗位已按看板执行。

## 任务编号映射（旧方案编号 → 看板正式编号）

| 旧编号 | 旧含义 | 看板正式编号 | 正式负责人 |
|---|---|---|---|
| T-001 | 仿真场景接口 | T-001 | 架构师（后端）/ 前端开发（UI） |
| T-002 | 采集服务化 | T-002 | 架构师 |
| T-003 | 转换与数据集浏览（原算法开发） | T-003 | 架构师（算法侧配合） |
| T-004 | 训练接线（原架构师） | T-005 | 前端开发 |
| T-005 | 评估 Web 化（原算法开发） | T-007 | 架构师（API）/ 前端开发（UI） |
| T-006 | 部署/回放接线（原架构师） | T-006 | 前端开发 |
| T-007 | 端到端验收（原测试） | T-009 | 测试 |
| — | 数据集浏览 | T-004 | 前端开发 |
| — | 交互缺陷修复 | T-008 | 前端开发 |
| — | 接口契约 | T-000 | 架构师 |

## 目标

在 Web 端打通 TienKung Dex 仿真的完整闭环：**启动场景 → 采集轨迹 → 转换数据集 → 训练 → 评估 → 部署/回放**。每步都从 CLI 包装为可调用服务并接到前端，消灭现有假数据。

## 改动范围（基于现有 GUI 增量优化，需求方 2026-12-14 强调）

现有 Web GUI 已完成很大一部分，本方案**在其基础上优化，不新建工程、不换技术栈、不重写页面**。

| 类别 | 具体范围 |
|---|---|
| 保留不动 | `frontend` 工程配置；Sidebar/TopBar/StatusBar/WorkflowStepper；shadcn/ui 组件；`apiClient.ts`；所有 hooks；`Simulation.tsx`、`RobotSetup.tsx`、`Workspace.tsx` 的 RME iframe；主题样式 |
| 改造的现有文件 | `pages/Training.tsx`、`pages/Deployment.tsx`、`pages/Datasets.tsx` |
| 后端增量 | 扩展 `services/simulation_service.py`、`routers/simulation.py`；新增采集/转换/评估的服务与路由；复用 `jobs.py` / `inference.py` / `datasets.py` 已有 API |
| 明确不做 | 不新建前端目录、不引入新框架、不重写已可用页面 |

## 现有命令链（容器内执行，路径以 `/thinker_sim`、`/thinker_il` 为前缀）

| 环节 | 命令 / 入口 | 产物 |
|---|---|---|
| 1. 仿真启动 | `cd /thinker_sim && UBT_SIM_TASK=UBTSim-TienkungDex-Parlor-v0 bash scripts/start_sim.sh` | 仿真场景 + ZMQ 桥（5755-5758）或 RME 桥（8081-8083/45678） |
| 2. 仿真采集 | `bash /thinker_sim/teleoperation/control/tienkung_dex/save_data.sh --batch 20` | `/thinker_sim/dataset/tienkung_dex/<epoch>/trajectory.hdf5` |
| 3. 数据转换 | `SRC_ROOT=/thinker_sim/dataset/tienkung_dex bash /thinker_il/scripts/convert/tienkung_dex/convert.sh --overwrite` | 数据集 `tienkung_dex_sim_pick_apple`（15fps，配置 `tienkung_dex_20d_1RGB_inspire.json`） |
| 4. 训练 | `bash /thinker_il/scripts/train/tienkung_dex/train.sh` | 配置 `train_config_tienkung_dex_sim_pick_apple.json`，默认 6 万步，checkpoint 落 `/thinker_il/model/` |
| 5. 评估 | `/lerobot/.venv/bin/python /thinker_il/scripts/eval/eval_policy.py --policy-path <ckpt> --dataset-path <dataset> --episodes 5 --inference-freq 1 --plot --device cuda` | MSE 指标与曲线 |
| 6. 部署/回放 | `/thinker_il/scripts/deploy/tienkung_dex/rollout.sh`；`inference_server.sh`；`/thinker_sim/teleoperation/tools/playback_tienkung_dex.py` | 仿真 rollout 与 episode 回放 |

## 任务与验收标准

### T-001 仿真场景接口（架构师）
- 把启动/停止/状态查询固化为后端服务，前端可一键操作。
- **验收**：Web 端选择 `UBTSim-TienkungDex-Parlor-v0` 可启动/停止，状态与实际进程一致。

### T-002 仿真采集服务化（架构师）
- 包装 `save_data.sh`，支持批次参数与进度回传。
- **验收**：Web 端触发采集后生成 `trajectory.hdf5`，路径回显且可继续转换。

### T-003 转换与数据集浏览（算法开发）
- 接入 `convert.sh`，数据集列表改读真实 API。
- **验收**：`Datasets.tsx` 不再有硬编码常量；可看到真实数据集元信息与 episode 列表。

### T-004 训练接线（架构师）
- 把 `jobs` API 接到 `Training.tsx`：数据集下拉、步数、保存间隔、启动/停止、WS 实时日志、loss 曲线、checkpoint 列表。
- **验收**：按钮不再是永久 disabled；曲线与 checkpoint 来自真实任务数据。

### T-005 评估 Web 化（算法开发）
- 包装 `eval_policy.py` 为 API，前端展示 MSE 与曲线。
- **验收**：训练完成后可选 checkpoint 一键评估，结果可追溯。

### T-006 部署/回放接线（架构师）
- 把 `inference` API 接到 `Deployment.tsx`，支持仿真 rollout 与 episode 回放。
- **验收**：可直接选择 T-004 产出的 checkpoint，无需手抄路径；假策略列表清除。

### T-007 端到端验收（测试）
- 全流程串跑一次，记录每步耗时、产物路径与问题。
- **验收**：产出验收报告；确认无假数据残留；确认仿真链路未触发真机 I/O。

## 风险

1. ~~**前端人力**：前端接线集中在架构师，负载偏重。~~ **已作废（PM 2026-12-14）**：编制已增至 5 人、前端开发单列，GUI 改造由前端开发承接，架构师只做后端与契约。
2. **安全边界**：M1 全程仿真，不得触碰真机 I/O。仿真必须 `ROS_DOMAIN_ID=146`，不得回退宿主 0（P0，架构师契约 §5.1.1）。R-002 假急停必须在 M3 真机启动前修复。
3. **变体差异**：Inspire 为主，BrainCo 的 20d 配置差异留到 M2（PM 2026-12-14 确认）；采集 API 保留 `variant` 参数供 M2 复用。

## PM 裁定汇总（2026-12-14）

| # | 事项 | 裁定 |
|---|---|---|
| 1 | 任务编号 | 以看板为准，本文档旧编号作废（见顶部映射表） |
| 2 | 风险 1 | 作废（前端开发已承接 GUI） |
| 3 | 算法侧边界 | 架构师交付 API+校验+路径回显；算法开发交脚本契约说明，不改脚本行为 |
| 4 | BrainCo | M1 不含，走 Inspire；`variant` 参数留 M2 |
| 5 | checkpoints 返回结构 | 可改为含 `path` 的结构化，部署页免手抄路径 |
| 6 | `inference_freq` | 验收必须回显该参数；不改脚本默认值，API 显式传 |
| 7 | 算法侧门禁 | T-009 增加两条：产物维度/帧率一致、结果含 `inference_freq`/`seed`/`device`/`dataset_path` |
| 8 | 量化阈值 | 启停耗时/日志延迟/MSE 均不设硬门禁，记录实测值作观察项 |
| 9 | 红线 vs T-008 | 仿真态允许 `/rme/control` 的 `estop` 验收；录制降级为"按钮可用+接口可达"，落盘移 M3；契约红线收窄为设备控制类 |
| 10 | ROS 域隔离 | P0 门禁，仿真必须 146，T-001/T-002 落实 |
| 11 | 曲线形态 | M1 以 `--plot` PNG 为准，不强制改脚本 |
| 12 | T-007 UI 归属 | 归前端开发，已补入其派工单 |
