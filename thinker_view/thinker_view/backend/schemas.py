"""WebGUI 内部 API 的 Pydantic 模型（/api/v1，与 ROS2 interfaces 无关）。"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

LeaseState = Literal["idle", "rme_control", "deploying", "inferencing", "replaying", "estopped"]
JobState = Literal["queued", "running", "succeeded", "failed", "stopped"]


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    transport: str
    execution_target: str
    rme_reachable: bool
    detail: str = ""


class DependencyStatus(BaseModel):
    name: str
    available: bool
    detail: str


class SystemStatus(BaseModel):
    cpu_percent: float
    memory_percent: float
    gpu: list[dict[str, Any]] = Field(default_factory=list)
    ports: list[dict[str, Any]] = Field(default_factory=list)
    dependencies: list[DependencyStatus] = Field(default_factory=list)


class RobotProfile(BaseModel):
    robot_id: str
    display_name: str
    target: Literal["real", "sim"] = "real"
    transport: Literal["rme", "legacy_ros2"]
    execution_target: str
    rme_model: str
    joint_config: str = ""
    rme_device_id: str = ""
    hand_type: str
    action_dim: int
    joint_names: list[str]
    camera_bindings: dict[str, Any] = Field(default_factory=dict)
    safety_limits: dict[str, Any] = Field(default_factory=dict)
    maturity: Literal["validated", "dry_run", "sdk_pending"] = "dry_run"


class RmeDevice(BaseModel):
    device_id: str
    model: str
    state: str
    connected: bool


class RobotStatus(BaseModel):
    robot_id: str
    connected: bool
    estopped: bool
    lease: LeaseState
    lease_owner: str | None = None
    joint_positions: list[float] = Field(default_factory=list)
    joint_names: list[str] = Field(default_factory=list)
    heartbeat_age_ms: int | None = None
    note: str = ""


class LeaseInfo(BaseModel):
    state: LeaseState
    owner: str | None
    reason: str
    can_control: bool
    gate_allowed: bool = False


class RmeGatewayConfig(BaseModel):
    mode: Literal["embedded", "external", "sim"]
    station_url: str
    ws_url: str
    gui_url: str


class SimulationOption(BaseModel):
    task: str
    scene_label: str
    robot_id: str
    robot_label: str
    description: str = ""
    hand_type: str = ""


class SimulationStatus(BaseModel):
    name: str
    exists: bool
    running: bool
    scene_running: bool = False
    status: str
    image: str = ""
    task: str = ""
    scene_label: str = ""
    robot_id: str = ""
    robot_label: str = ""
    transport: str = ""
    detail: str = ""
    # 契约 §5.1.1：仿真 ROS 域。-1 表示未知（容器不存在或 env 未读到）。
    ros_domain_id: int = -1
    # 期望域，供前端直观对比"当前域 / 要求域"。
    expected_ros_domain_id: int = 146
    # 域隔离是否通过：容器存在且当前域 == 期望域。P0 门禁字段。
    domain_isolated: bool = False


class SimulationActionResult(BaseModel):
    ok: bool
    action: str
    output: str


class DatasetInfo(BaseModel):
    name: str
    path: str
    codebase_version: str
    fps: int
    total_episodes: int
    total_frames: int
    robot_type: str
    observation_dim: int
    action_dim: int
    cameras: list[str] = Field(default_factory=list)
    joint_names: list[str] = Field(default_factory=list)


class EpisodeInfo(BaseModel):
    episode_index: int
    num_frames: int
    duration_sec: float
    task_index: int = 0
    video_path: str | None = None
    thumbnail_url: str | None = None


class JobCreateRequest(BaseModel):
    dataset: str
    config_path: str | None = None
    output_dir: str | None = None
    steps: int | None = None
    batch_size: int | None = None
    save_freq: int | None = None
    resume: bool = False


class JobInfo(BaseModel):
    job_id: str
    state: JobState
    stage: str
    progress: float
    dataset: str
    output_dir: str
    created_at: datetime
    updated_at: datetime
    error: str | None = None
    checkpoints: list[str] = Field(default_factory=list)


class JobMetrics(BaseModel):
    job_id: str
    step: int
    loss: float | None = None
    learning_rate: float | None = None
    grad_norm: float | None = None


TaskKind = Literal["train", "collect", "convert", "eval", "edit", "export"]
TaskState = Literal["queued", "running", "succeeded", "failed", "stopped"]


class TaskCounters(BaseModel):
    """仅 collect/convert 有值；done = 已尝试集数，failed 单独计。"""

    done: int = 0
    total: int = 0
    failed: int = 0


class TaskArtifacts(BaseModel):
    output_dir: str | None = None
    dataset: str | None = None
    checkpoints: list[str] = Field(default_factory=list)
    results_path: str | None = None


class TaskInfo(BaseModel):
    """契约 §4：采集/转换/评估共用的任务视图（train 仍用 JobInfo）。"""

    task_id: str
    kind: TaskKind
    state: TaskState
    stage: str = ""
    progress: float = -1.0  # 0~1；-1 表示不可估算
    created_at: datetime
    updated_at: datetime
    error: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    artifacts: TaskArtifacts = Field(default_factory=TaskArtifacts)
    counters: TaskCounters | None = None


class CollectRequest(BaseModel):
    """契约 §5.1：包装 save_data.sh --batch <episodes>。"""

    task: str = "UBTSim-TienkungDex-Parlor-v0"
    episodes: int = 20
    variant: Literal["inspire", "brainco"] = "inspire"
    randomize_apple: bool = False
    output_dir: str | None = None


class TrainingConfig(BaseModel):
    """契约 §5.4：Training 配置下拉项。path 为容器内路径。"""

    path: str
    name: str
    target: Literal["sim", "real"]
    hand_type: str
    action_dim: int | None = None
    steps_default: int | None = None


class ConvertRequest(BaseModel):
    """契约 §5.2：包装 convert.sh。src_root 默认取采集产物目录。"""

    src_root: str | None = None  # 默认 /thinker_sim/dataset/tienkung_dex
    repo_id: str = "tienkung_dex_sim_pick_apple"
    fps: int = 15
    config: str | None = None  # 配置文件名或绝对路径；默认走脚本自带 config
    overwrite: bool = False
    save_one: bool = False


class CheckpointInfo(BaseModel):
    """契约 §7.1：替代旧的 string[]，让前端无需拼路径或手抄。"""

    name: str
    path: str  # 指向 .../checkpoints/<name>/pretrained_model
    step: int | None = None  # 目录名可解析为步数时给出，"last" 等为 None
    model: str  # /thinker_il/model 下一级目录名，供 POST /eval 的 model 参数
    job_id: str
    dataset: str
    updated_at: datetime


class DeployRequest(BaseModel):
    robot_id: str
    policy_ref: str
    mode: Literal["rollout", "inference_server"]
    duration_sec: int | None = None
    fps: int | None = None
    camera_port: int = 5558
    device_id: str = "tienkung_dex"


class RuntimeStatus(BaseModel):
    runtime_id: str
    robot_id: str
    mode: str
    # succeeded：正常退出（退出码 0）；stopped：人工停止；failed：异常退出。
    # inference_service._pump 实际会产出 succeeded，缺该枚举会导致 response_model 校验 500。
    state: Literal["starting", "running", "succeeded", "stopped", "failed"]
    policy_ref: str
    started_at: datetime
    error: str | None = None


class RecordRequest(BaseModel):
    robot_id: str
    rme_device_id: str = ""
    dataset_name: str
    task_name: str
    fps: int = 30
    max_frames: int = 1200
    state_source: Literal["rme_status", "action_echo", "state_delta"] = "rme_status"
    action_source: Literal["action_echo", "gui_capture", "state_delta"] = "action_echo"
    cameras: list[str] = Field(default_factory=list)
    state_joints: list[str] = Field(default_factory=list)
    action_joints: list[str] = Field(default_factory=list)
    hand_channels: list[str] = Field(default_factory=list)


class RecordStatus(BaseModel):
    recording: bool
    robot_id: str
    dataset_name: str
    frames: int
    action_source: Literal["capture", "action_echo", "state_delta"]
    warning: str | None = None


class LeaseAcquireRequest(BaseModel):
    robot_id: str
    owner: str
    state: Literal["rme_control", "deploying", "inferencing", "replaying"]


class LeaseReleaseRequest(BaseModel):
    robot_id: str
    owner: str


class ControlMessageRequest(BaseModel):
    robot_id: str
    owner: str
    message: dict[str, Any]


class EstopRequest(BaseModel):
    robot_id: str
    enabled: bool = True


class GateDecision(BaseModel):
    allowed: bool
    reason: str
    action: list[float] | None = None
    action_source: str = "none"


class HubUploadRequest(BaseModel):
    kind: Literal["dataset", "model"]
    source: str
    repo_id: str
    private: bool = False


class HubTask(BaseModel):
    task_id: str
    kind: str
    repo_id: str
    state: Literal["uploading", "done", "failed"]
    progress: float
    error: str | None = None


# ---------------------------------------------------------------- R-003（契约 v1.0）
class ImportRequest(BaseModel):
    """契约 §3：只接受 v3 目录；HDF5 一律 422 指向接入层。"""

    source: str  # local_path | hub_repo | upload（阶段 1 仅 local_path）
    path: str | None = None  # source=local_path：v3 数据集目录
    repo_id: str | None = None  # 登记名，缺省取 path 末级目录名
    hub_repo: str | None = None  # 阶段 1 不支持


class ExportRequest(BaseModel):
    """契约 §5：target 枚举 + 独立地址字段；始终 v3。"""

    target: str  # local_path | hub_repo
    format: str = "v3"  # 非 v3 → 422
    path: str | None = None  # target=local_path：目标目录
    repo_id: str | None = None  # target=hub_repo：HF repo_id
    private: bool = False


class ExportInfo(BaseModel):
    """契约 §5：本地导出回执（字段有源：入参与源 info.json）。"""

    name: str
    target_path: str
    format: Literal["v3"] = "v3"
    codebase_version: str


class EditRequest(BaseModel):
    """契约 §4：op 分发；slice_features 的 params 见契约 §4.2。"""

    op: str  # 6 种 op，阶段 2 的 5 种返回 422
    params: dict[str, Any] = Field(default_factory=dict)


class EvalRequest(BaseModel):
    """契约 §5.3：只收 model/checkpoint/dataset，不收绝对路径。"""

    model: str
    checkpoint: str
    dataset: str
    episodes: int | None = None
    start_episode: int = 0
    max_steps: int | None = None
    inference_freq: int = 1  # 契约默认 1（脚本默认 20，两者 MSE 不可比）
    device: Literal["cuda", "cpu"] = "cuda"
    seed: int = 0
    plot: bool = True


class EvalEpisode(BaseModel):
    episode: int
    mse: float
    mse_per_joint: list[float] = Field(default_factory=list)
    n_steps: int


class EvalSummary(BaseModel):
    n_episodes: int
    mean_mse: float
    std_mse: float
    min_mse: float
    max_mse: float
    mean_mse_per_joint: list[float] = Field(default_factory=list)


class EvalPlot(BaseModel):
    episode: int
    name: str
    url: str


class EvalResult(BaseModel):
    """契约 §5.3：扁平字段与 summary 同源冗余；v0.1 已发布字段名保持不变。"""

    task_id: str
    model: str
    checkpoint: str
    dataset: str
    policy_type: str
    action_dim: int
    action_names: list[str] = Field(default_factory=list)
    episodes_evaluated: int
    mse_overall: float
    per_dim_mse: list[float] = Field(default_factory=list)
    inference_freq: int
    device: str
    seed: int
    results_path: str
    summary: EvalSummary
    episodes: list[EvalEpisode] = Field(default_factory=list)
    skipped: int = 0
    plots: list[EvalPlot] = Field(default_factory=list)
    curve: None = None

    # 请求回显：静默截断可见性（算法 §6 #1）
    episodes_requested: int | None = None
