export type LeaseState =
  | "idle"
  | "rme_control"
  | "deploying"
  | "inferencing"
  | "replaying"
  | "estopped";

export type JobState = "queued" | "running" | "succeeded" | "failed" | "stopped";

export interface HealthInfo {
  status: "ok" | "degraded";
  version: string;
  transport: string;
  execution_target: string;
  rme_reachable: boolean;
  detail: string;
}

export interface RobotProfile {
  robot_id: string;
  display_name: string;
  target?: RobotTarget;
  transport: "rme" | "legacy_ros2";
  execution_target: string;
  rme_model: string;
  joint_config?: string;
  rme_device_id?: string;
  hand_type: string;
  action_dim: number;
  joint_names: string[];
  camera_bindings: Record<string, unknown>;
  safety_limits: Record<string, unknown>;
  maturity: "validated" | "dry_run" | "sdk_pending";
}

export type RobotTarget = "real" | "sim";

export interface RobotDeviceConfig {
  id: string;
  name: string;
  target: RobotTarget;
  robotId: string;
  profileId: string;
  deviceId: string;
  leaseRobotId: string;
  stationUrl: string;
  transport: "rme" | "legacy_ros2";
  executionTarget: string;
  handType: string;
  actionDim: number;
  actionJoints?: string[];
  observationJoints?: string[];
  cameras?: string[];
  capture?: {
    fps: number;
    stateSource: "rme_status" | "action_echo" | "state_delta";
    actionSource: "action_echo" | "gui_capture" | "state_delta";
  };
  maturity: "validated" | "dry_run" | "sdk_pending";
  createdAt: string;
}

export interface RmeDevice {
  id: string;
  model?: string;
  state?: string;
  connected?: boolean;
}

export interface GateDecision {
  allowed: boolean;
  reason: string;
  action: number[] | null;
  action_source: string;
}

export interface RmeGatewayConfig {
  mode: "embedded" | "external" | "sim";
  station_url: string;
  ws_url: string;
  gui_url: string;
}

export interface RecordStatus {
  recording: boolean;
  robot_id: string;
  dataset_name: string;
  frames: number;
  action_source: string;
  warning?: string | null;
}

export interface RmeJointInfo {
  name: string;
  sdkName?: string;
  group?: string;
  part?: string;
  type?: string | null;
  controllable?: boolean;
}

export interface RmeCapabilities {
  deviceId?: string | null;
  modelId?: string | null;
  capabilities?: Record<string, boolean>;
  hands?: {
    vendor?: string;
    sides?: Record<string, unknown>;
  };
  deviceJoints?: RmeJointInfo[];
  modelJoints?: RmeJointInfo[];
}

export interface SimulationOption {
  task: string;
  scene_label: string;
  robot_id: string;
  robot_label: string;
  description: string;
  hand_type: string;
}

export interface SimulationStatus {
  name: string;
  exists: boolean;
  running: boolean;
  scene_running: boolean;
  status: string;
  image: string;
  task: string;
  scene_label: string;
  robot_id: string;
  robot_label: string;
  transport: string;
  detail: string;
  ros_domain_id: number;
  expected_ros_domain_id: number;
  domain_isolated: boolean;
}

export interface SimulationActionResult {
  ok: boolean;
  action: string;
  output: string;
}

export type TaskKind = "train" | "collect" | "convert" | "eval" | "edit" | "export";
export type TaskState = "queued" | "running" | "succeeded" | "failed" | "stopped";

export interface TaskInfo {
  task_id: string;
  kind: TaskKind;
  state: TaskState;
  stage: string;
  progress: number;
  created_at: string;
  updated_at: string;
  error: string | null;
  params: Record<string, unknown>;
  artifacts: {
    output_dir?: string | null;
    dataset?: string | null;
    checkpoints?: string[];
    results_path?: string | null;
  };
  counters: { done: number; total: number; failed: number } | null;
}

export interface RobotStatus {
  robot_id: string;
  connected: boolean;
  estopped: boolean;
  lease: LeaseState;
  lease_owner: string | null;
  joint_positions: number[];
  joint_names: string[];
  heartbeat_age_ms: number | null;
  note: string;
}

export interface LeaseInfo {
  state: LeaseState;
  owner: string | null;
  reason: string;
  can_control: boolean;
  gate_allowed: boolean;
}

// T-011 契约 §2.2：GET /datasets/dimension-profiles → DimensionProfile[]
export interface DimensionProfile {
  id: string;
  name: string;
  description: string;
  robot_type: string;
  source_dims: number;
  features: string[];
  names: string[];
  dim: number;
}

// T-011 契约 §5.1：target=local_path 时 POST /datasets/{name}/export 同步返回
export interface ExportInfo {
  name: string;
  target_path: string;
  format: "v3";
  codebase_version: string;
}

export interface DatasetInfo {
  name: string;
  path: string;
  codebase_version: string;
  fps: number;
  total_episodes: number;
  total_frames: number;
  robot_type: string;
  observation_dim: number;
  action_dim: number;
  cameras: string[];
  joint_names: string[];
}

export interface EpisodeInfo {
  episode_index: number;
  num_frames: number;
  duration_sec: number;
  task_index: number;
  video_path: string | null;
  thumbnail_url: string | null;
}

export interface JobInfo {
  job_id: string;
  state: JobState;
  stage: string;
  progress: number;
  dataset: string;
  output_dir: string;
  created_at: string;
  updated_at: string;
  error: string | null;
  checkpoints: string[];
}

export interface JobMetrics {
  job_id: string;
  step: number;
  loss: number | null;
  learning_rate: number | null;
  grad_norm: number | null;
}

export interface CheckpointInfo {
  name: string;
  path: string;
  step: number | null;
  model: string;
  job_id: string;
  dataset: string;
  updated_at: string;
}

export interface TrainingConfig {
  path: string;
  name: string;
  target: "sim" | "real";
  hand_type: string;
  action_dim: number | null;
  steps_default: number | null;
}

export interface RuntimeStatus {
  runtime_id: string;
  robot_id: string;
  mode: string;
  state: "starting" | "running" | "succeeded" | "stopped" | "failed";
  policy_ref: string;
  started_at: string;
  error: string | null;
}

export interface HubTask {
  task_id: string;
  kind: string;
  repo_id: string;
  state: "uploading" | "done" | "failed";
  progress: number;
  error: string | null;
}
