# T-012（算法侧）：`slice_features` v3→v3 维度切片实现说明

> 撰写：算法开发 · 日期：2026-12-15 · 里程碑/需求：R-003 阶段 1 · 依赖：T-011 契约（参数命名待对齐）
> 状态：**实现 + 单测 + 真实数据集验证已完成，代码已由 PM 安全提交入库**（子模块 commit `5bac075a`，根仓库 gitlink 随 `628a71b`；见 §7）
> 供架构师 T-014（`POST /datasets/{name}/edit`）接入、测试 T-016 写断言

## 1. 交付物

| 文件 | 改动 |
|---|---|
| `thinker_il/lerobot/src/lerobot/datasets/dataset_tools.py` | ①新增 `slice_features(dataset, slices, output_dir, repo_id)`；②`_copy_data_with_feature_changes(...)` 增 `transform_features` / `copy_stats` 参数（对指定列按索引取子集，复用原 parquet 拷贝框架）；③`_copy_episodes_metadata_and_stats(...)` 增 `copy_stats` 开关 |
| `thinker_il/lerobot/src/lerobot/datasets/__init__.py` | 导出 `slice_features` |
| `thinker_il/lerobot/src/lerobot/scripts/lerobot_edit_dataset.py` | 新增 `--operation.type slice_features`（`SliceFeaturesConfig{features, indices, names}` + `handle_slice_features` + 分发） |
| `thinker_il/lerobot/tests/datasets/test_slice_features.py` | 新增 16 条单测 |
| `thinker_il/config/dimension_profiles/*.json` | 3 个预设模板（全量 20d / 右臂 7d / 右手 13d） |

## 2. Python API

```python
from lerobot.datasets.dataset_tools import slice_features

new_ds = slice_features(
    dataset,                                   # LeRobotDataset（源，只读不改）
    slices={                                   # 逐 feature 指定（可只给一个）
        "observation.state": {"names": ["shoulder_pitch_r_joint", ...]},  # 或 {"indices": [0,1,...]}
        "action": {"indices": [0, 1, 2, 3, 4, 5, 6]},
    },
    output_dir="/thinker_il/dataset/tienkung_dex_sim_pick_apple_7d",  # 目标数据集目录（含 meta/）
    repo_id="tienkung_dex_sim_pick_apple_7d",
)
```

语义与约束：

- `indices` 与 `names` **二选一**；保持给定顺序（可重排，如 `[5,2,0]`），**不允许重复**；越界/不存在即 `ValueError`。
- 仅支持 **1-D 数值向量 feature**（如 `observation.state` / `action`）；`image`/`video`/`string`/多维 feature 拒绝。
- 必须至少保留 1 维；`slices` 不能为空；未列出的 feature 原样拷贝（视频文件亦拷贝）。
- **非破坏性**：源目录不写任何文件；源数据集与新数据集同路径时（in-place）不会发生（`LeRobotDatasetMetadata.create` 要求目标目录不存在，天然防覆盖）。
- `repo_id` 缺省 = `f"{dataset.repo_id}_sliced"`；`output_dir` 缺省 = `HF_LEROBOT_HOME/<repo_id>`。

## 3. CLI（推荐 T-014 用此形式，与 convert/eval 同为容器内 exec）

```bash
docker exec -i thinker-train bash -lc '
  cd /tmp && PYTHONPATH=/thinker_il/lerobot/src HF_HUB_OFFLINE=1 \
  /lerobot/.venv/bin/lerobot-edit-dataset \
    --repo_id tienkung_dex_sim_pick_apple \
    --root /thinker_il/dataset/tienkung_dex_sim_pick_apple \
    --new_repo_id tienkung_dex_sim_pick_apple_7d \
    --new_root /thinker_il/dataset/tienkung_dex_sim_pick_apple_7d \
    --operation.type slice_features \
    --operation.names "[\"shoulder_pitch_r_joint\", ..., \"wrist_roll_r_joint\"]"
'
# 按索引：--operation.indices "[0, 1, 2, 3, 4, 5, 6]"
# 只切部分 feature：--operation.features "[\"observation.state\"]"（默认 state+action）
```
> **已知文档笔误（非功能）**：脚本内置 docstring 示例 `lerobot_edit_dataset.py:108` 误把 `--new_root` 写成 `/thinker_il/dataset`（父目录）；实现语义见 `:362 output_path = Path(new_root)`，即**目标数据集目录本身**，以本节 §3 示例与契约 §4.2 为准。T-014 `build_argv` 已用正确语义，无需改代码。

**关键语义（易错，务必按此实现）**：

| 项 | 语义 |
|---|---|
| `--new_root` | **目标数据集目录本身**（如 `/thinker_il/dataset/<new_repo_id>`），**不是**父目录。与 `--new_repo_id` 等价（都缺省时 `HF_LEROBOT_HOME/<new_repo_id>`） |
| `--root` | 源数据集目录本身 |
| `--new_repo_id` 与 `--repo_id` 相同 | 会触发 in-place 备份逻辑（`get_output_path` 把源移走成 `<name>_old`）→ **T-014 必须禁止（要求 new_repo_id ≠ repo_id），保持"非破坏性不改源"** |
| 环境 | 必须带 `PYTHONPATH=/thinker_il/lerobot/src`（镜像 lerobot 缺 `datasets/__init__.py`，`环境事实.md` #28）；建议 `HF_HUB_OFFLINE=1` |
| exec 工作目录 | 任意（不用依赖 cwd）；但不要 `cd /thinker_il`（`import lerobot` 会撞仓库同名目录，建议 `cd /tmp`） |
| 输出 | 成功 `exit 0`，日志含 `Dataset saved to <dir>` 与逐 feature 的 `shape=/names=`；参数/校验错误抛 `ValueError`（traceback、`exit 1`），与脚本一致无可解析错误码 → **后端须先按 §4 规则前置校验，或在 stderr 中识别 `ValueError: ` 首行** |

若需要 state/action **各自不同**的子集，CLI 不支持（`names`/`indices` 对 `features` 一致）；此时由后端用 Python 一行调用 `slice_features(..., slices={...})`，或告知我加 `--operation.slices_json`。

## 4. 前置校验清单（后端验完再 exec，避免返回 500 语义）

| 校验 | 不满足时建议响应 |
|---|---|
| `repo_id` / 源目录存在且有 `meta/info.json` | 404 |
| `new_repo_id` ≠ `repo_id`，目标目录不存在 | 409（已存在） / 422（同名） |
| `features` ⊆ 源 features 且为 1-D 数值向量（非 image/video） | 422 `feature 不支持切片` |
| `names` 全在源 `names` 中且无重复（或 `indices` ⊆ `[0, dim)` 且无重复） | 422 `未知通道名/索引越界/重复` |
| `indices` 与 `names` 二选一非空 | 422 |

## 5. 产物结构（实测）

- `meta/info.json`：被切 feature 的 `shape` 变 `[k]`、`names` 变所选子序列；其余 feature（视频 `[3,360,640]` 等）、`fps`/`total_episodes`/`total_frames`/`total_tasks`/`splits` 不变；`codebase_version=v3.0`。
- `data/chunk-*/file-*.parquet`：行数不变；被切列为子集（逐元素相等）。
- `videos/**`：按原路径拷贝（`file-000.mp4` 等），帧数与源一致。
- `meta/stats.json`：被切数值 feature 重算（shape 与 `k` 一致）；**未受影响统计（视频、index/timestamp/frame_index/episode_index/task_index）从源补齐**。

## 6. 验证记录（2026-12-15）

| 项 | 命令 / 对象 | 结果 |
|---|---|---|
| 单测 | `cd /thinker_il/lerobot && PYTHONPATH=/thinker_il/lerobot/src /lerobot/.venv/bin/python -m pytest tests/datasets/test_slice_features.py -q` | **16 passed**（按名/按索引/重排/stats 重算/源不变哈希/参数校验 12 例/非向量拒绝） |
| 回归 | `pytest tests/datasets/test_slice_features.py tests/datasets/test_dataset_tools.py -q`（容器内） | **65 passed, 2 failed**；失败为 `test_convert_image_to_video_dataset*`，原因 `OfflineModeIsEnabled`（需联网下载 `lerobot/pusht_image`），**与本改动无关** |
| 真实数据（5 集/2662 帧，20d→7d） | 对 `/thinker_il/dataset/tienkung_dex_sim_pick_apple` 跑 CLI（`--operation.names` 7 个臂通道）→ `/tmp/slice_test/tienkung_dex_sim_pick_apple_7d` | `info.json`：state/action `shape=[7]` `names=7`，其余 2662 帧/5 集/1 任务不变；parquet 2662 行且 `max|dst − src[:, :7]| = 0.0`；`stats`：action/state `mean` 形状 20→7 且与手算均值一致，视频/index/timestamp 统计与源**逐值相等**；视频拷贝 2662 帧可解码；**源仍为 20 维/2662 行（未被修改）** |
| 预设模板 | 3 个 json 的 `names` 逐一对照源 `observation.state.names` | 20/7/13 全匹配，无缺失 |

> 未实测项：in-place（`new_repo_id == repo_id`）分支故意未跑（会移动源目录，违背非破坏性；两端均禁止即可）；大集（多 chunk/多视频文件）性能未测，`_copy_data_with_feature_changes` 逐文件处理，复杂度与源文件数线性。

## 7. T-011 契约对齐 & 代码状态

- **已对齐（2026-12-15，T-011 契约 v1.0 发布后逐字段核对）**：契约 `R-003-v3数据接口契约.md §4.2` **逐字采纳**本实现 CLI 参数（`operation.features/indices/names`、`new_root`=目标数据集目录本身、禁止 `new_repo_id==repo_id`、须 PYTHONPATH/`cd /tmp`）；切片语义裁定与本实现一致（indices/names 二选一不可同时给、重复拒绝、保持输入序、空子集拒绝、仅 1-D 数值 feature）。契约 §2.2 profile schema 与本实现 §7 及 3 个真实 JSON 文件字段逐字一致（`id/name/description/robot_type/source_dims/features/names/dim`）。
  - **无需改代码**（契约 §8「算法开发（T-012）」行明确）。
  - **归属澄清**：契约 §4.2「全量模板 no-op 不产新数据集」（任务 succeeded / `artifacts.dataset=null` / `stage="维度无变化…"`）由**后端前置校验**实现（§4.2 末行「后端须前置校验上表全部项再 exec」），**不是本 CLI 的职责**；本 `slice_features` 被传入全量子集时仍会拷贝产出新集（符合其"按给定子集切片"语义），后端应在 exec 前拦截 no-op。已回复架构师确认，无语义出入。
- **代码已提交（2026-12-15 PM 统一提交）**：4 文件（3 改 + 1 新测试）原在工作区，因本地 detached（HEAD=7a3a24e7 被 `origin/tienkung-patches` 包含）直接提交会游离丢失，PM 先 checkout 跟踪分支 `tienkung-patches`（commit 未变、改动完好）再提交 → **子模块 commit `5bac075a`，已 push `origin/tienkung-patches`；根仓库 gitlink 随 `628a71b` 推送**。代码已安全入库，不会游离丢失。
- **模板 schema**：
  ```json
  {"id":"dex_right_arm_7d","name":"右臂 7 维","description":"...","robot_type":"tienkung_dex",
   "source_dims":20,"features":["observation.state","action"],"names":["..."],"dim":7}
  ```
  建议前端下拉读 `id/name/description/dim/names`，选定后提交 `names` 给 edit API（同时支持自由勾选任意通道 = 直接传 `names` 子集）。
