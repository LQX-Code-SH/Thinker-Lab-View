import type { RobotDeviceConfig, RobotProfile, RobotTarget } from "@/lib/types";

const ROBOTS_KEY = "thinker-labview.robots";
const OWNER_KEY = "thinker-labview.owner";

export const DEFAULT_PROFILE: RobotProfile = {
  robot_id: "tienkung_dex",
  display_name: "TienKung Dex",
  transport: "rme",
  execution_target: "docker",
  rme_model: "tienkung_dex",
  joint_config: "tienkung_dex_brainco_13",
  rme_device_id: "tienkung_dex",
  hand_type: "brainco_6",
  action_dim: 13,
  joint_names: [],
  camera_bindings: {},
  safety_limits: {},
  maturity: "dry_run",
};

function uniqueId(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return crypto.randomUUID();
  }
  return `robot-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

export function getOwnerId(): string {
  const existing = localStorage.getItem(OWNER_KEY);
  if (existing) {
    return existing;
  }
  const owner = `labview-${uniqueId().slice(0, 8)}`;
  localStorage.setItem(OWNER_KEY, owner);
  return owner;
}

export function normalizeRobotConfigs(input: unknown): RobotDeviceConfig[] {
  if (!Array.isArray(input)) {
    return [];
  }
  return (input as RobotDeviceConfig[])
    .filter((robot) => robot && typeof robot.id === "string" && robot.id)
    .map((robot) => ({
      ...robot,
      target: robot.target === "sim" ? "sim" : "real",
      leaseRobotId: robot.leaseRobotId || robot.robotId.replace(/_sim$/, ""),
      actionJoints: robot.actionJoints ?? [],
      observationJoints: robot.observationJoints ?? [],
      cameras: robot.cameras ?? [],
      capture: robot.capture ?? { fps: 30, stateSource: "rme_status", actionSource: "action_echo" },
      stationUrl: robot.stationUrl ?? "",
    }));
}

export function loadRobots(): RobotDeviceConfig[] {
  try {
    const raw = localStorage.getItem(ROBOTS_KEY);
    if (!raw) {
      return [];
    }
    return normalizeRobotConfigs(JSON.parse(raw));
  } catch {
    return [];
  }
}

export function saveRobots(robots: RobotDeviceConfig[]): void {
  localStorage.setItem(ROBOTS_KEY, JSON.stringify(robots));
}

export function profileTarget(profile: RobotProfile): RobotTarget {
  return profile.target ?? (profile.robot_id.endsWith("_sim") ? "sim" : "real");
}

export function profileToRobot(
  profile: RobotProfile,
  nameOverride?: string,
  deviceIdOverride?: string,
  stationUrlOverride?: string,
): RobotDeviceConfig {
  return {
    id: uniqueId(),
    name: nameOverride || profile.display_name || profile.robot_id,
    target: profileTarget(profile),
    robotId: profile.robot_id,
    profileId: profile.robot_id,
    deviceId: deviceIdOverride || profile.rme_device_id || profile.robot_id,
    leaseRobotId: profile.rme_model || profile.robot_id.replace(/_sim$/, ""),
    stationUrl: stationUrlOverride ?? "",
    transport: profile.transport,
    executionTarget: profile.execution_target,
    handType: profile.hand_type,
    actionDim: profile.action_dim,
    actionJoints: profile.joint_names,
    observationJoints: profile.joint_names,
    cameras: Object.keys(profile.camera_bindings ?? {}),
    capture: { fps: 30, stateSource: "rme_status", actionSource: "action_echo" },
    maturity: profile.maturity,
    createdAt: new Date().toISOString(),
  };
}

export function nextRobotId(): string {
  return uniqueId();
}
