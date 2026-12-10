#!/bin/bash
set -euo pipefail

# 容器内只启动 RME 协议桥接（dry-run），不启动 Isaac Sim GUI。
# 默认 Dex；设置 ROBOT=walker_s2 可校验 S2 协议映射。
ROBOT="${ROBOT:-${UBT_SIM_ROBOT:-tienkung_dex}}"
if [ "$ROBOT" = "walker_s2" ]; then
    CONFIG="${UBT_SIM_RME_CONFIG:-/thinker_sim/teleoperation/bridges/walker_s2/walker_s2_bridge_config.yaml}"
    JOINT_MAP="${UBT_SIM_RME_JOINT_MAP:-/thinker_sim/teleoperation/bridges/rme/joint_map_walker_s2.yaml}"
    EXTRA_ARGS=(--model walker_s2 --device-id sim-walker-s2 --robot-id walker_s2 --variant gripper --hand-type gripper --command-format walker_s2)
else
    CONFIG="${UBT_SIM_RME_CONFIG:-/thinker_sim/teleoperation/bridges/tienkung_dex/bridge_config.yaml}"
    JOINT_MAP="${UBT_SIM_RME_JOINT_MAP:-/thinker_sim/teleoperation/bridges/rme/joint_map_tienkung_dex.yaml}"
    EXTRA_ARGS=(--robot-id tienkung_dex)
fi

exec /usr/bin/python3 /thinker_sim/teleoperation/bridges/rme/rme_sim_bridge.py \
    --config "$CONFIG" --joint-map "$JOINT_MAP" \
    --dry-run \
    --labview-api "${LABVIEW_API_URL:-http://127.0.0.1/api/v1}" \
    --beacon-target-port "${RME_SIM_BEACON_TARGET:-45679}" \
    --host "${RME_SIM_HOST:-127.0.0.1}" \
    "${EXTRA_ARGS[@]}"
