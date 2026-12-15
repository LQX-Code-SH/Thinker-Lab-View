# TienKung Dex 仿真训练 baseline 待命方案

> 撰写：算法开发 · 日期：2026-12-15 · 里程碑：M1 · 状态：**待命，未启动**（PM 2026-12-15 裁定）
> 用途：PM 通知启动 baseline 时照此执行；本文只固化「命令 + 口径 + 复现项」，**不含任何实测指标**（尚未运行，不得当结果引用）。

## 0. 为什么待命（启动条件）

PM 2026-12-15 裁定：thinker-sim 容器占 **4.89/8GB** 显存，暂不并行跑训练避免 OOM。启动条件二选一，由 PM 通知：

1. M1 的 T-009 端到端验收告一段落；或
2. 仿真容器释放显存。

未收到 PM 通知前：**不启动训练、不空转找活**；只维护本文与待命状态。

## 1. 前置事实（带 file:line 证据，2026-12-15 核实）

| 项 | 事实 | 证据 |
|---|---|---|
| 数据集已就绪 | `tienkung_dex_sim_pick_apple`，5 集 / 2662 帧，架构师 T-003 API 产出（正式目录 `/thinker_il/dataset/tienkung_dex_sim_pick_apple`） | 训练配置 `thinker_il/scripts/train/tienkung_dex/configs/train_config_tienkung_dex_sim_pick_apple.json:3-4`；工作进度.md「发现」节 |
| 训练配置 | 同上 JSON（ACT / 20D / 1 RGB）；通过 `--config_path` 整份加载，CLI 仅在显式设环境变量时覆盖 | `train.sh:1-6,55,64-74,81-84` |
| 训练容器 | `thinker-train`（Up 2 hours，本轮实测）；`/thinker_il` rw、`/thinker_sim:ro` | `环境事实.md` #28 第二条；`docker ps` 本轮实测 |
| 训练 CLI 可执行 | `/lerobot/.venv/bin/lerobot-train --help` 本轮实测正常（有一条 GR00TN15Config 告警，非失败） | 本轮 `docker exec thinker-train ... lerobot-train --help` |
| lerobot 导入 | 本轮实测：有无 `PYTHONPATH=/thinker_il/lerobot/src` 均可导入 `PreTrainedConfig` / `LeRobotDataset`（较 `环境事实.md` #28 记录的 P1 已变化，疑似已 `pip install -e`）；仍建议命令里带 `PYTHONPATH` 作稳妥兜底 | 本轮 `docker exec thinker-train ... python -c "from lerobot.configs import PreTrainedConfig; from lerobot.datasets import LeRobotDataset"` 两种形态均 OK |
| 评估脚本 | `thinker_il/scripts/eval/eval_policy.py`；输出 JSON 真实字段见 §5 | `eval_policy.py:555-592` |

## 2. 启动命令（收到 PM 通知后照此执行）

### 2.1 训练（推荐用 train.sh，与配置同源）

```bash
# 宿主机执行；默认配置即 sim_pick_apple，不传覆盖参数以保 baseline 可比
docker exec -i thinker-train bash -lc '
  cd /thinker_il &&
  export PYTHONPATH=/thinker_il/lerobot/src HF_HUB_OFFLINE=1 &&
  bash scripts/train/tienkung_dex/train.sh
'
```

> **路径修正（PM 2026-12-15 实测）**：原写 `cd /thinker_il/lerobot` 是错的——容器内 `train.sh` 在 `/thinker_il/scripts/train/tienkung_dex/train.sh`，不在 lerobot 子目录下。实测 `cd /thinker_il/lerobot` 报 `No such file or directory`。

**快速测试 checkpoint（非 baseline，仅用于 D/E/F 组接口验收）**：

```bash
docker exec -i thinker-train bash -lc '
  cd /thinker_il &&
  export PYTHONPATH=/thinker_il/lerobot/src HF_HUB_OFFLINE=1 STEPS=100 SAVE_FREQ=50 \
    OUTPUT_DIR=/thinker_il/model/tienkung_dex_test_ckpt &&
  bash scripts/train/tienkung_dex/train.sh
'
```

> 100 步 / save_freq=50，约 21 秒产出 `checkpoints/000050`、`000100`、`last`；**不代表算法效果**，只作接口验收被测对象。基线训练仍按上面的 60000 步执行。
```

等价直调（排查 train.sh 覆盖逻辑时用）：

```bash
docker exec -i thinker-train bash -lc '
  cd /thinker_il/lerobot &&
  PYTHONPATH=/thinker_il/lerobot/src HF_HUB_OFFLINE=1 \
  /lerobot/.venv/bin/lerobot-train \
    --config_path=/thinker_il/scripts/train/tienkung_dex/configs/train_config_tienkung_dex_sim_pick_apple.json
'
```

> 约束：baseline **不传任何覆盖参数**（`STEPS/BATCH_SIZE/SEED/OUTPUT_DIR` 全部用配置值），否则与他人结果不可比；如需降 batch 避开 OOM，须在实验记录里显式写清覆盖值并标注"非标准 baseline"。

### 2.2 关键配置（直接决定可复现性）

| 项 | 值 | 证据（配置文件行） |
|---|---|---|
| dataset repo_id / root | `tienkung_dex_sim_pick_apple` / `/thinker_il/dataset/tienkung_dex_sim_pick_apple` | `:3-4` |
| policy | `act`，`n_obs_steps=1`，`chunk_size=50`，`n_action_steps=20` | `:10,13,43-44` |
| 输入 | 视觉 `[3,360,640]`、state `[20]`；输出 action `[20]` | `:19-41` |
| 归一化 | VISUAL/STATE/ACTION 均 `MEAN_STD`；`use_imagenet_stats=true` | `:6,14-18` |
| 网络 | resnet18（IMAGENET1K_V1 预训练）、dim_model 512、4 编码/1 解码层、VAE latent 32、kl_weight 5.0、dropout 0.1 | `:45-60` |
| 优化 | adamw，lr 5e-5、weight_decay 1e-4、grad_clip_norm 10.0、betas (0.9,0.999) | `:60-63,77-87` |
| 训练规模 | steps 60000、batch_size 16、num_workers 8、seed **100000** | `:68-71` |
| 评估/保存 | eval_freq 1000、log_freq 200、save_freq 10000 | `:72-75` |
| 输出 | `/thinker_il/model/tienkung_dex_sim_pick_apple_act` | `:65-66` |

## 3. 评估命令（训练完成后）

```bash
docker exec -i thinker-train bash -lc '
  cd /tmp &&
  PYTHONPATH=/thinker_il/lerobot/src HF_HUB_OFFLINE=1 \
  /lerobot/.venv/bin/python /thinker_il/scripts/eval/eval_policy.py \
    --policy-path /thinker_il/model/tienkung_dex_sim_pick_apple_act/checkpoints/last/pretrained_model \
    --dataset-path /thinker_il/dataset/tienkung_dex_sim_pick_apple \
    --episodes 5 \
    --inference-freq 1 \
    --device cuda \
    --seed 0 \
    --plot \
    --plot-dir /thinker_il/output/eval/dex_baseline/plots \
    --output /thinker_il/output/eval/dex_baseline/results.json
'
```

> 口径固定（不固定则不可比）：
> - `--inference-freq 1`（逐帧推理）。脚本默认取 policy `n_action_steps=20`；不显式传 1 会与本文结果不可比（`eval_policy.py:413-418`，契约 §5.3 / PM 裁定）。
> - `--episodes` 是**数量**不是列表（`eval_policy.py:332`）；固定 5 集便于与既有核对口径对齐。
> - `--policy-path` 指 `checkpoints/last/pretrained_model`（须含 `config.json` + `model.safetensors`；`last` 为符号链接，解析目录时须跳过，见 `工作进度.md` 对接记录）。
> - 设备回退：`--device cuda` 无卡时脚本自动回退 CPU 且算成功；`results.json.device` 回显实际设备，判定以回显为准（`eval_policy.py:561`）。

## 4. 预期指标（口径，不是数值门禁）

- **不预设 MSE 数值阈值**：测试与 PM 已裁定 MSE 绝对值**不作验收门禁**（离线训练集口径），最终可用性判据是**仿真回注任务成功率**（`沟通记录.md` 测试口径行）。baseline 只负责产出"可复现的实测数值 + 复现项齐全"。
- 结果 JSON 的**必备复现项**（缺一即不可作为验收依据，PM 门禁）：`policy_path` / `dataset_path` / `episodes` / `inference_freq` / `seed` / `device`（+ `summary.mean_mse` / `summary.mean_mse_per_joint`）。
- **合理性观察项**（非门禁）：`mean_mse` 量级应远小于动作幅值；20 维 `mean_mse_per_joint` 右臂 7 维与右手 13 维应均有下降、无整段平直（若手部全平直回查 `hdf5_mapping`，测试口径）。

## 5. 结果字段映射（脚本 → 契约，勿混用）

脚本 `results.json` 真实字段（`eval_policy.py:555-592`）：

```
policy_path, dataset_path, policy_type, action_dim, device, seed, use_amp,
inference_freq, chunk_size, joint_names,
summary: { n_episodes, mean_mse, std_mse, min_mse, max_mse, mean_mse_per_joint },
episodes: [ { episode, mse, mse_per_joint, n_steps, ... } ]
```

契约 `EvalResult` 由后端映射（`文档/架构设计/M1-接口契约.md:300-304`）：

| 契约字段 | 来源 |
|---|---|
| `mse_overall` | `summary.mean_mse` |
| `per_dim_mse` | `summary.mean_mse_per_joint`（长度 = action_dim） |
| `episodes_evaluated` | `summary.n_episodes` |
| `action_names` | `joint_names` |

> 注意：脚本**没有** `mse_overall` / `per_dim_mse` 字面字段；那是契约层别名。核对脚本产物时按 `mean_mse` 系列，核对 API 响应时按契约别名，勿相互套用。

## 6. 实验记录三件套（启动后必须落到本文或新实验记录）

1. **配置**：`train_config_tienkung_dex_sim_pick_apple.json` 路径 + 实际生效覆盖（应为无）。
2. **数据/模型**：数据集版本（5 集/2662 帧）、checkpoint 路径（含 `last` 解析到的具体 step）、`results.json` 路径。
3. **指标与复现**：§3 评估命令原样、`summary.*` 数值、`device` 回显、`inference_freq` 回显、seed。

待 PM 通知启动后，将本节填成实测记录（追加"实测结果"节），并把结论同步到 `工作进度.md` 与 `进度汇报/当前状态.md`。

## 7. 变更记录

| 日期 | 变更 |
|---|---|
| 2026-12-15 | 初版待命方案（PM 裁定 GPU 暂缓；命令与口径经本轮 file:line 核实；未运行、无实测指标） |
