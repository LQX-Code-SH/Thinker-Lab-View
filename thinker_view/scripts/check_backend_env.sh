#!/bin/bash
# 后端开发环境自检（测试 R2 要求的可照抄命令汇总）
# 用途：一次性确认后端可装包、可启动、可跑单测。
# 用法：bash thinker_view/scripts/check_backend_env.sh [--run-tests]
# 退出码：0 全部通过；1 存在 FAIL。
#
# 关键点（踩过的坑，2026-12-15）：
# 1. 系统 pytest 6.2.5 与 anyio 4.16 插件冲突 → 用项目 .venv 装 pytest>=8；
# 2. 镜像/系统 ROS2 在 pytest11 注册了 launch_testing / launch_ros，pytest 9 下
#    hookspec 变更会 INTERNALERROR → 必须 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
#    并显式 `-p pytest_asyncio.plugin`；
# 3. `thinker_view` 必须 `pip install -e .`，否则仓库根起 uvicorn 时成为命名空间包，
#    `from thinker_view import __version__` 报 ImportError。

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
VIEW="$ROOT/thinker_view"
RUN_TESTS=0
[ "${1:-}" = "--run-tests" ] && RUN_TESTS=1

FAILS=0
ok()   { echo "[OK]   $1"; }
fail() { echo "[FAIL] $1"; FAILS=$((FAILS + 1)); }
info() { echo "[INFO] $1"; }

cd "$VIEW" || { fail "目录不存在: $VIEW"; exit 1; }

# 1. venv
if [ -x "$VIEW/.venv/bin/python" ]; then
    ok "venv 存在: $VIEW/.venv ($("$VIEW/.venv/bin/python" -V 2>&1))"
else
    fail "venv 不存在：cd thinker_view && python3 -m venv --system-site-packages .venv"
fi

# 2. pytest 版本
if [ -x "$VIEW/.venv/bin/python" ]; then
    PV="$("$VIEW/.venv/bin/python" -m pytest --version 2>&1 | head -1)"
    if echo "$PV" | grep -qE 'pytest [89]\.'; then
        ok "pytest: $PV"
    else
        fail "pytest 版本不符（期望 >=8）: $PV"
    fi
fi

# 3. 包可导入（editable 安装）
if [ -x "$VIEW/.venv/bin/python" ]; then
    if "$VIEW/.venv/bin/python" -c "import thinker_view; print(thinker_view.__version__)" >/dev/null 2>&1; then
        ok "thinker_view 可导入（$("$VIEW/.venv/bin/python" -c 'import thinker_view;print(thinker_view.__version__)')）"
    else
        fail "thinker_view 不可导入：.venv/bin/pip install -e ."
    fi
fi

# 4. 端口占用（默认 18010 供自测）
if ss -ltn 2>/dev/null | awk '{print $4}' | grep -qE '[:.]18010$'; then
    info "端口 18010 已被占用（已有后端在跑，可直接 curl）"
else
    info "端口 18010 空闲"
fi

# 5. 可照抄命令
cat <<'EOF'

--- 可照抄命令 ---
# ① 建环境并装包（一次）
cd thinker_view
python3 -m venv --system-site-packages .venv
.venv/bin/pip install -U "setuptools>=68" "pytest>=8" "pytest-asyncio>=0.23"
.venv/bin/pip install -e .

# ② 起后端（宿主机直跑须带 LABVIEW_* 路径，见环境事实 #30）
LABVIEW_DATA_DIR=$PWD/../thinker_il/dataset \
LABVIEW_MODEL_DIR=$PWD/../thinker_il/model \
LABVIEW_OUTPUT_DIR=$PWD/../thinker_il/output \
LABVIEW_CONFIG_DIR=$PWD/../thinker_il/config \
.venv/bin/python -m uvicorn thinker_view.backend.app:app --host 127.0.0.1 --port 18010
curl -s http://127.0.0.1:18010/api/v1/health

# ③ 跑后端单测（必须禁 ROS pytest 插件自动加载）
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest thinker_view/backend/tests -q -p pytest_asyncio.plugin
# 期望：22 passed / 2 failed（缺真实数据集夹具）/ 2 skipped
EOF

# 6. 可选：真跑单测
if [ "$RUN_TESTS" = "1" ] && [ -x "$VIEW/.venv/bin/python" ]; then
    OUT="$(PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 "$VIEW/.venv/bin/python" -m pytest thinker_view/backend/tests -q -p pytest_asyncio.plugin 2>&1 | tail -3)"
    echo "[INFO] 单测尾部输出："
    echo "$OUT"
fi

if [ "$FAILS" -eq 0 ]; then
    echo "[RESULT] 全部通过"
    exit 0
fi
echo "[RESULT] 失败 $FAILS 项"
exit 1
