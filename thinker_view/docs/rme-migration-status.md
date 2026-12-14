# 仿真迁移到 RME 的状态

## 当前状态

- **legacy_ros2（默认）**：仿真仍使用原有 ROS2-ZMQ bridge，入口 `thinker_sim/scripts/start_sim.sh`。
- **rme（TienKung Dex 已接入）**：`thinker_sim/teleoperation/bridges/rme/rme_sim_bridge.py` 对外提供与真机 dex_bridge 一致的 UDP beacon 45678 + WS 8081/8082/8083，内部复用 ZMQ cmd/status/jpeg 端口，不改 Isaac Sim 侧。
- **rme（Walker S2 基础接入）**：新增 `joint_map_walker_s2.yaml`，`start_sim.sh` 支持 S2 分支；当前开放 17D body + gripper 命令格式，31D V4 手仍需扩展仿真 USD/action_process。

```bash
# TienKung Dex
UBT_SIM_TRANSPORT=rme UBT_SIM_TASK=UBTSim-TienkungDex-Brainco-Parlor-v0 \
  bash scripts/start_sim.sh

# Walker S2（17D body + gripper）
UBT_SIM_TRANSPORT=rme UBT_SIM_TASK=UBTSim-WalkerS2-PartSorting-v0 \
  bash scripts/start_sim.sh
```

RME GUI / LabView 可像发现真机一样发现 `sim-tienkung-dex` 或 `sim-walker-s2`。S2 dry-run 已验证 beacon / welcome / WS 端口就绪。

## 安全

`rme_sim_bridge` 内置 `SimGate`：控制消息必须持有 LabView `RobotLease`，`estop` 始终放行；非 dry-run 模式禁止 `--no-gate`。服务绑定 `127.0.0.1`，只经 ingress 443 暴露。

## 仍待迁移

- Walker S2 的 31D V4 手指仿真（当前只做 17D body + gripper）；Walker C1、TienKung Pro 的 RME sim bridge。
- `play_trajectory` 已实现（`rme_sim_bridge.py:376,414`，需 `frames` 列表）；`hand_targets` 仍按机型 `command_format` 决定是否支持。
- 真机链路依赖的 station 8090、ControlGate、nginx 443 单入口在仿真下只能验证协议连通与 GUI 发现，不能验证真实部署的隔离与鉴权边界。

## 仿真替代不了的部分

- 力控/接触、真实 estop 与故障态、时序抖动。
- 真实相机光学、深度、曝光；C1 仿真只有 RGB。
- SDK 全语义（开发者模式、下肢控制、真实手型量纲）。
- S2/C1 端口相同，同一时刻只能运行一个机型。
