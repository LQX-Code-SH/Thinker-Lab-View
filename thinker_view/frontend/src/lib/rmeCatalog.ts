export interface RmeCatalogSelection {
  model: string;
  endEffector?: string;
}

export function rmeCatalogSelection(robotId: string, handType: string): RmeCatalogSelection {
  if (robotId.startsWith("tienkung_dex")) {
    if (handType.includes("brainco")) {
      return { model: "walker-tienkung-dex", endEffector: "brainco" };
    }
    if (handType.includes("inspire")) {
      return { model: "walker-tienkung-dex", endEffector: "inspire" };
    }
    if (handType === "none" || handType === "gripper") {
      return { model: "walker-tienkung-dex", endEffector: "none" };
    }
    return { model: "walker-tienkung-dex" };
  }

  if (robotId.startsWith("walker_s2")) {
    if (handType.includes("v4")) {
      return { model: "walker-s2", endEffector: "hand_v4" };
    }
    if (handType.includes("v3")) {
      return { model: "walker-s2", endEffector: "hand_v3" };
    }
    if (handType.includes("gripper") || handType.includes("clamp")) {
      return { model: "walker-s2", endEffector: "gripper" };
    }
    return { model: "walker-s2" };
  }

  if (robotId.startsWith("walker_c1")) {
    return { model: "walker-c1" };
  }

  if (robotId.startsWith("tienkung_pro")) {
    return { model: "walker-tienkung-pro", endEffector: "hands" };
  }

  return { model: robotId };
}
