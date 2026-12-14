#!/bin/bash
# M1 仿真环境自检（契约 §5.1.1 / 测试 T-009 前置检查）
# 用途：在跑仿真启停、采集、转换、训练、评估前，一次性确认环境是否就绪。
# 用法：
#   bash scripts/check_sim_env.sh                 # 期望 ROS 域 146
#   bash scripts/check_sim_env.sh --domain 146    # 显式指定
#   bash scripts/check_sim_env.sh --quiet         # 只输出失败项
# 退出码：0 全部通过；1 存在 FAIL。
#
# 说明：容器名/端口与后端 settings 对齐（sim_container=thinker-sim、
# sim_session_url=127.0.0.1:8091、Dex ZMQ 5755-5758、RME 8081-8083 + beacon 45678）。

set -uo pipefail

CONTAINER="${UBT_SIM_CONTAINER:-thinker-sim}"
SESSION_URL="${UBT_SIM_SESSION_URL:-http://127.0.0.1:8091}"
DOMAIN="${LABVIEW_SIM_ROS_DOMAIN_ID:-146}"
QUIET=0
FAILS=0

while [ $# -gt 0 ]; do
    case "$1" in
        --domain) DOMAIN="${2:?--domain 需要一个数值}"; shift 2 ;;
        --container) CONTAINER="${2:?--container 需要一个容器名}"; shift 2 ;;
        --session-url) SESSION_URL="${2:?--session-url 需要一个 URL}"; shift 2 ;;
        --quiet) QUIET=1; shift ;;
        -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
        *) echo "未知参数: $1" >&2; exit 2 ;;
    esac
done

ok()   { [ "$QUIET" -eq 1 ] || echo "[OK]   $1"; }
fail() { echo "[FAIL] $1"; FAILS=$((FAILS + 1)); }
info() { [ "$QUIET" -eq 1 ] || echo "[INFO] $1"; }

# 1. docker 可用
if command -v docker >/dev/null 2>&1; then
    ok "docker CLI 可用"
else
    fail "docker CLI 不可用（需 Docker + NVIDIA Container Toolkit）"
    echo "[RESULT] 失败 1 项：缺少 docker，后续检查跳过"
    exit 1
fi

# 2. 容器存在且运行
STATE="$(docker inspect -f '{{.State.Status}}' "$CONTAINER" 2>/dev/null || echo "missing")"
if [ "$STATE" = "missing" ]; then
    fail "仿真容器不存在: $CONTAINER（期望 running；未创建时需先 POST /simulation/start 或 docker compose --profile sim up -d）"
elif [ "$STATE" = "running" ]; then
    ok "仿真容器运行中: $CONTAINER"
else
    fail "仿真容器状态为 $STATE（期望 running）: $CONTAINER"
fi

# 3. ROS 域隔离（P0 门禁）
ACTUAL_DOMAIN="$(docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$CONTAINER" 2>/dev/null \
    | sed -n 's/^ROS_DOMAIN_ID=//p' | head -n1)"
if [ -z "$ACTUAL_DOMAIN" ]; then
    fail "容器未设置 ROS_DOMAIN_ID（会落回 ROS 默认域 0 = 真机同域）；期望 $DOMAIN"
elif [ "$ACTUAL_DOMAIN" = "$DOMAIN" ]; then
    ok "ROS_DOMAIN_ID=$ACTUAL_DOMAIN（与真机隔离）"
else
    fail "ROS_DOMAIN_ID=$ACTUAL_DOMAIN，期望 $DOMAIN（与真机同域风险，需 POST /simulation/container/recreate）"
fi

# 4. GPU
if command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi -L >/dev/null 2>&1; then
    GPU_NAME="$(nvidia-smi --query-gpu=name --format=csv,noheader 2>/dev/null | head -n1)"
    ok "GPU 可用: ${GPU_NAME:-unknown}"
else
    fail "nvidia-smi 不可用（训练/评估需 GPU；评估可回退 CPU 但训练不可）"
fi

# 5. 挂载
for path in /thinker_sim /thinker_il; do
    if docker exec "$CONTAINER" test -d "$path" 2>/dev/null; then
        ok "容器内挂载存在: $path"
    else
        fail "容器内挂载缺失: $path（仿真/IL 资产不可读）"
    fi
done

# 6. 采集脚本与训练配置
if docker exec "$CONTAINER" test -f /thinker_sim/teleoperation/control/tienkung_dex/save_data.sh 2>/dev/null; then
    ok "采集脚本存在: save_data.sh"
else
    fail "采集脚本缺失: /thinker_sim/teleoperation/control/tienkung_dex/save_data.sh"
fi
if docker exec "$CONTAINER" test -f /thinker_il/scripts/train/tienkung_dex/configs/train_config_tienkung_dex_sim_pick_apple.json 2>/dev/null; then
    ok "M1 训练配置存在: train_config_tienkung_dex_sim_pick_apple.json"
else
    info "容器内未找到 sim 训练配置（T-003/T-007 前不影响启停与采集）"
fi

# 7. 会话接口
if command -v curl >/dev/null 2>&1; then
    if curl -fsS --max-time 3 "$SESSION_URL/health" >/dev/null 2>&1; then
        ok "会话接口可达: $SESSION_URL/health"
    else
        fail "会话接口不可达: $SESSION_URL/health（容器在跑但场景会话未起，启停会走容器回退路径）"
    fi
else
    info "curl 不可用，跳过会话接口检查"
fi

# 8. 端口占用（Dex ZMQ 5755-5758；RME 8081-8083 / beacon 45678）
check_port() {
    local port="$1" label="$2"
    if command -v ss >/dev/null 2>&1 && ss -ltn 2>/dev/null | awk '{print $4}' | grep -qE "[:.]${port}\$"; then
        ok "端口监听: $port（$label）"
    else
        info "端口未监听: $port（$label）—— 场景未起时属正常"
    fi
}
for p in 5755 5756 5757 5758; do check_port "$p" "Dex ZMQ"; done
for p in 8081 8082 8083 45678; do check_port "$p" "RME bridge"; done

# 9. 结果
if [ "$FAILS" -eq 0 ]; then
    echo "[RESULT] 全部通过（ROS 域 $DOMAIN）"
    exit 0
fi
echo "[RESULT] 失败 $FAILS 项"
exit 1
