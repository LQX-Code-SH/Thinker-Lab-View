#!/bin/bash
# Docker environment variables for Isaac Sim container
# 容器名可覆盖：同一台机器上可能有其它项目的历史容器也用 ubt-sim 这个名字
# （实测存在一个挂载 /home/liu/work/UBTECH-IL-LAB/ubt_sim 的旧 ubt-sim）。
# 后端 settings.sim_container 默认 thinker-sim，故用：
#   UBT_SIM_CONTAINER_NAME=thinker-sim bash run.sh start
CONTAINER_NAME="${UBT_SIM_CONTAINER_NAME:-ubt-sim}"
IMAGE="${UBT_SIM_IMAGE:-ubt-sim-isaac:latest}"
BASE_IMAGE="nvcr.nju.edu.cn/nvidia/isaac-lab:2.2.0"
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CACHE_DIR="${PROJECT_DIR}/shell/isaac-sim"
PIP_MIRROR="-i https://pypi.tuna.tsinghua.edu.cn/simple"
# P0（契约 §5.1.1）：仿真必须与真机隔离。真机默认域 0，仿真默认 146。
# 需要与真机同域时显式 UBT_SIM_ROS_DOMAIN_ID=0（不推荐，仅调试）。
ROS_DOMAIN_ID="${UBT_SIM_ROS_DOMAIN_ID:-146}"
# 仿真传输：legacy_ros2（默认）或 rme（RME-compatible bridge，当前支持 TienKung Dex）
UBT_SIM_TRANSPORT="${UBT_SIM_TRANSPORT:-legacy_ros2}"
# 默认桥接脚本；walker_c1 等机型由 UBT_SIM_ROBOT 在 run.sh bridge-start 中分派
BRIDGE_SCRIPT="${UBT_SIM_BRIDGE_SCRIPT:-/thinker_sim/teleoperation/bridges/tienkung_pro/tienkung_pro_ros2_zmq_bridge.py}"
FASTRTPS_DEFAULT_PROFILES_FILE="/thinker_sim/docker/fastdds_no_shm.xml"
