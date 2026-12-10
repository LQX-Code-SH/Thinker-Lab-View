#!/usr/bin/env bash
set -euo pipefail

LABVIEW_API="${LABVIEW_API:-https://127.0.0.1/api/v1}"
ROBOT_ID="${ROBOT_ID:-tienkung_dex}"
POLICY_REF="${POLICY_REF:-/thinker_il/dataset/regression_rollout_src/checkpoints/last/pretrained_model}"
DURATION_SEC="${DURATION_SEC:-5}"
FPS="${FPS:-10}"
CAMERA_PORT="${CAMERA_PORT:-5758}"
DEVICE_ID="${DEVICE_ID:-sim-tienkung-dex}"
OWNER="${OWNER:-rollout-smoke}"
TIMEOUT_SEC="${TIMEOUT_SEC:-180}"

api() {
  curl -sk "$@"
}

json_field() {
  python3 -c 'import json,sys; print(json.load(sys.stdin).get(sys.argv[1], ""))' "$1"
}

trap 'api -X POST "$LABVIEW_API/rme/lease/release" -H "Content-Type: application/json" -d "{\"robot_id\":\"$ROBOT_ID\",\"owner\":\"$OWNER\"}" >/dev/null 2>&1 || true' EXIT

echo "[rollout-smoke] acquire lease: robot=$ROBOT_ID owner=$OWNER"
api -X POST "$LABVIEW_API/rme/lease/acquire" \
  -H 'Content-Type: application/json' \
  -d "{\"robot_id\":\"$ROBOT_ID\",\"owner\":\"$OWNER\",\"state\":\"deploying\"}" >/dev/null

echo "[rollout-smoke] start rollout: policy=$POLICY_REF duration=${DURATION_SEC}s fps=$FPS camera=$CAMERA_PORT"
RUNTIME_ID=$(api -X POST "$LABVIEW_API/inference/start" \
  -H 'Content-Type: application/json' \
  -d "{\"robot_id\":\"$ROBOT_ID\",\"policy_ref\":\"$POLICY_REF\",\"mode\":\"rollout\",\"duration_sec\":$DURATION_SEC,\"fps\":$FPS,\"camera_port\":$CAMERA_PORT,\"device_id\":\"$DEVICE_ID\"}" \
  | json_field runtime_id)

if [[ -z "$RUNTIME_ID" ]]; then
  echo "[rollout-smoke] failed to start inference" >&2
  exit 1
fi

for _ in $(seq 1 $((TIMEOUT_SEC / 5))); do
  STATE=$(api "$LABVIEW_API/inference/$RUNTIME_ID" | json_field state)
  case "$STATE" in
    succeeded)
      echo "[rollout-smoke] PASS runtime=$RUNTIME_ID"
      exit 0
      ;;
    failed)
      echo "[rollout-smoke] FAIL runtime=$RUNTIME_ID" >&2
      api "$LABVIEW_API/inference/$RUNTIME_ID/logs?limit=200" >&2 || true
      exit 1
      ;;
  esac
  sleep 5
done

echo "[rollout-smoke] TIMEOUT runtime=$RUNTIME_ID last_state=$STATE" >&2
api "$LABVIEW_API/inference/$RUNTIME_ID/logs?limit=200" >&2 || true
exit 1
