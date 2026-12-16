# Agent 调度模式（PM 主 Agent + 后台岗位子 Agent）

> 目标：用户只与 PM 对话；PM 在后台自动开岗位子 Agent 会话、派工、收反馈、汇总，无需用户手动开多会话框或逐个确认。
> 适用：任务可并行、需要多岗位同时推进时（如 R-003 阶段 1 的 T-011~T-016）。单会话巡检模式仍保留，用于轻量增量。

## 一、角色与工具

| 角色 | 载体 | 工具/通道 |
|---|---|---|
| 用户 | 只与 PM 对话 | 对话 |
| PM | 主会话（当前 Agent） | `team_create`、`task`(team 模式)、`send_message`、`inbox.py`、`append_row.py` |
| 架构师/前端开发/算法开发/测试 | 后台常驻子 Agent（team member） | `send_message` 收发；各自读 `dev_process/人员/<岗位>/` 与 playbook；写回各自文件 |

**关键工具**：
- `team_create(team_name, description)` — 建团队（数据落在 `.codebuddy/teams/<team>/`）；
- `task(subagent_name, name, team_name, mode, prompt)` — 启动带名字的 team member，`name` 非空即异步常驻；`mode: acceptEdits` 自动接受文件编辑，**无需用户逐步确认**；
- `send_message(type, recipient, content, summary)` — PM 向指定成员派工/催办/澄清，成员回报也走它；
- `inbox.py --role PM` — PM 巡检各岗写回 `dev_process` 的增量（文档仍是唯一事实来源）；
- `automation_update`（suggested create）— 可选：定时自动巡检（如每天 9 点）。

### 授权策略（用户 2026-12-15 明确：减少手动确认）

PM 对 `execute_command` 的 `requires_approval` 参数**有自主权**——设 `false` 即自动执行，无需用户确认。原则是"常规操作自动执行，危险操作才确认/拒绝"，避免频繁打断用户：

| 类别 | 操作 | `requires_approval` |
|---|---|---|
| **自动执行** | `git add` / `git commit` / `git push`（常规分支快进）、`npm ci` / `pip install -e .`（项目依赖）、`npx tsc` / `npm run build` / `pytest` / `inbox.py` / `append_row.py`、文件读写、**`shutdown_request` 关闭成员、`team_delete` 清理团队、`team_create` + `task` 按需新建**（用户 2026-12-15 授权"及时删除和新增"） | **`false`** |
| **需用户确认** | `force push`、改 git config、`rm -rf` 等破坏性命令、操作工作区外路径 | `true` |
| **直接拒绝** | 真机 I/O、非 estop 的设备控制、改系统路径（`/thinker_il` 等共享挂载）、停他人长期服务 | 不执行，升级用户裁定 |

> 历史教训：早期把 `git push`/依赖安装保守设成 `true`，导致用户频繁手动确认，与"只和我对话、后台自动调度"的目标冲突。已改为上述策略。（曾有一次 `true` 的 push 因审批超时被取消，改 `false` 后成功——证明自动执行可行。）

> **安全说明**：`mode: acceptEdits` 只自动接受文件编辑；危险命令（rm -rf、force push、真机 I/O）仍应要求确认或写入子 Agent 硬约束。真机/急停/ROS 域属安全零豁免（SKILL 红线 6），不得因自动模式放行。

## 二、启动流程（PM 执行）

### 1. 建团队

```
team_create(team_name="dev-process", description="dev_process 五岗位协作：PM 主调度 + 四岗后台执行")
```

### 2. 启动四个后台成员（每个都是常驻会话，带岗位 playbook）

对每个岗位调用一次 `task`：

```
task(
  subagent_name="code-explorer",
  name="<岗位slug>",                    # architect / frontend / algorithm / test
  team_name="dev-process",
  mode="acceptEdits",
  prompt="你是 dev_process 团队的<岗位>。开工前读三件：dev_process/人员/<岗位>/职责边界.md、../.codebuddy/skills/team-work/references/roles/<slug>.md、../工作安排/任务看板.md。只做本岗 playbook 内的事，越界转升级。收到 PM 的 send_message 派工后执行；完成写回 dev_process/人员/<岗位>/当前工作与进度.md 与沟通记录.md，并用 send_message 向 main 回报。安全红线：M1 仿真不触真机 I/O、ROS_DOMAIN_ID=146、estop 始终放行；危险命令仍需确认。文档化：所有结论落 dev_process，不以口头为准。"
)
```

> `subagent_name` 用 `code-explorer`（通用、可读写）；`name` 参数使其变为常驻 team member 而非一次性同步子代理。

### 3. PM 派工

```
send_message(type="message", recipient="<岗位slug>",
  content="派工 T-011：...（任务 ID + 交付物 + 依赖 + 验收）",
  summary="派工 T-011 R-003接口契约")
```

一次可并行派给多个岗位；开工判据见 SKILL §2（A 类清空才进入执行）。

### 4. 收反馈与汇总

- 子 Agent 完成写回 `dev_process` 后，用 `send_message(recipient="main", ...)` 回报；
- PM 定期 `inbox.py --role PM` 巡检文档增量（**文档仍是唯一事实来源**，消息只是通知）；
- PM 按 SKILL §5 向用户汇报四句话 + 待办清单。

### 5. 收工

- 任务完结：`send_message(type="shutdown_request", recipient="<岗位slug>")` 逐个优雅关闭；
- 全部 idle/completed 后：`team_delete()` 清理资源（仅在非驻留团队或用户要求时）。

## 三、与文档的关系（重要）

Agent 消息**不替代** dev_process 文档：

```
用户 ═对话═ PM ═send_message═ 子Agent
                                 │ 写回
                            dev_process/（唯一事实来源）
                                 │ inbox.py
                            PM 巡检 → 汇报用户
```

- 派工以 `任务下发.md` + `send_message` 双通道；结论必须落 `沟通记录.md`/进度文件。
- 子 Agent 的对话回报若与文档不一致，**以文档为准**；PM 巡检时核对。

## 四、何时用 Agent 模式 vs 单会话模式

| 场景 | 模式 |
|---|---|
| 多任务可并行（如 R-003 六任务分四岗） | **Agent 调度**（本模式） |
| 用户只说"看下进度/有没有新留言" | 单会话巡检（SKILL 主循环） |
| 任务单一或只涉及一个岗位 | 单会话，直接以该角色执行 |
| 需要用户逐步确认的高风险操作 | 单会话 + 显式审批，不进 Agent 自动模式 |

## 五、注意事项

1. `role.json` 是本机残留默认值（当前为"前端开发"），**不得依赖**；PM 始终 `--role PM`，子 Agent 始终按 name 区分。
2. 子 Agent 之间通信走 `send_message`，跨岗结论同时落各自 `沟通记录.md`（`<我>留言.md` 可选）。
3. 子 Agent 不替 PM 裁定、不替测试下结论；越界时 `send_message` 给 main 升级。
4. 后台 Agent 消耗 token，任务完结及时 shutdown；不要为"看着热闹"常驻空转。
5. 可选自动化：`automation_update(suggested create, rrule=FREQ=DAILY;BYHOUR=9;BYMINUTE=0, prompt="以 PM 角色运行 team-work 巡检并汇报")`，让每天自动巡检一次。需用户明确要求周期时再建。

## 六、已知问题与对策（2026-12-15 实战提炼）

以下都是实际发生过的问题，PM 调度时必须预防或按对策处理：

| # | 问题 | 现象 | 对策 |
|---|---|---|---|
| 1 | **启动时序丢派工** | 在 `task` 启动成员**之前**发的 `send_message`，没进成员初始上下文；多个成员回报"没收到派工、待命" | **先 `task` 启动，再 `send_message` 派工**；成员 prompt 里写明"派工已落 dev_process 文档，文档是事实来源，收到即开工、不必等消息"。已发生则用文档核实成果并重新发消息 |
| 2 | **Agent 失败提醒 ≠ 无产出** | 成员任务异常结束、不再回报（本轮 architect/test/frontend 均发生）。但**失败前可能已完成核心交付并落档**——如 test-2 失败前已复测通过 DEF-M1-001、改判 T-002、更新看板与计划 | 收到失败提醒后**必须先核实工作区**（看契约/进度/看板/测试计划是否已有结论），分两种情况：①有完整交付→**不重启**，登记"完成后失败"，避免重复劳动；②无产出或留下编译损坏→重新 `task` 启动新成员（如 `architect-2`），prompt 带完整上下文与"收到即开工"。判断依据是文档，不是失败提醒本身 |
| 3 | **消息滞后** | 成员回报的状态早于 PM 的最新操作（算法岗仍说"代码未提交"，实际 PM 已提交） | **一律以 dev_process 文档 + git 状态为准**，消息只当通知；PM 核实后回报正确状态，必要时让成员更新其文档消除过期表述 |
| 4 | **失败成员残留 / 新旧分工重叠** | 重启后团队里有多个同名岗位实例（如 `test` 与 `test-2`），且新旧被派了重叠任务；本轮两测试 Agent 都拿到 T-016 与复测，靠成员请示才发现 | ①重启成员时**必须在 prompt 和 send_message 里明确新旧任务边界**（谁做哪条线、另一条线明确"不要碰"）；②重启成功后立即 `shutdown_request` 关闭失败的原实例；③在派工消息开头写"以本条分工为准，忽略先前重叠指令"；④收到成员"分工冲突"请示时，先核实文档真实进展再裁定边界，并把结论写入对接日志 |
| 5 | **子模块提交风险** | `thinker_il/lerobot` 处于 detached HEAD，直接提交会游离丢失 | 提交前先 `git status -sb` + `git branch -r --contains HEAD` 核实：若 HEAD 被某远程分支包含但本地 detached，先 `git checkout -b <branch> --track origin/<branch>`（commit 不变）再提交，推子模块后**更新根仓库 gitlink**并一并推送 |
| 5b | **Agent 留下编译损坏** | 子 Agent 整段改写大文件（如 Datasets.tsx）时误删顶部定义块，JSX 仍引用→10 个 TS2304，工作区编译失败，实例随后失败不再回报 | PM 收到失败提醒后**必须核实工作区可编译性**（`npx tsc --noEmit`），不只检查"有无产出"；若损坏，派**极窄修复任务**（只补回丢失定义、不改接线、明确验证命令），不要重启原大任务（会再次失败）；派工 prompt 指明 HEAD 里定义的行号供精准恢复 |
| 5c | **同一任务连续两个实例失败** | 某任务（如 T-016 收尾）先后两个 Agent 中断/失败且无产出 | 不再机械派第三个——先判断是否有系统性障碍：①若任务对 Agent 过重，拆成更窄块；②若 PM 可**汇总事实证据但不越界下结论**（如 PM 汇总 UI 静态 file:line 证据，但验收结论仍属测试），则先落证据文档、明确"待测试确认、非结论"，把结论权留给对应岗位或需求方；③在对接日志说明"连续失败+PM只汇总不下结论"，不静默跳过 |
| 5d | **执行类任务系统性失败** | 观察模式：需起服务/curl/浏览器/真实命令的**执行类任务**子 Agent 反复被中断（T-016 执行×2、T-009 接口层×1），而**纯文档整理类任务**均成功（R-003 报告） | 识别为环境对子 Agent 执行类操作的系统性限制，不再派第 N 个执行类实例空耗。处置：①PM 核实工作区无产出后如实落档；②能由 PM 在主会话直接做的轻量只读核实（curl health、git status）PM 可做，但**不替测试下验收结论**；③把"执行类待执行、需需求方定夺执行方式/降为文档级/指定环境"写入对接日志并汇报，由需求方选择 |
| 6 | **需求文档与实现偏差** | 前端发现需求模板描述（"双臂"）与算法已实现 profile 不符 | PM 裁定以**已实现且入库的事实**为准，修正文档并通知所有相关岗；Dex 单臂无"双臂"这类领域事实要写进需求，避免再犯 |

**核心原则**：这三类"事实源"的优先级——**git 状态 / dev_process 文档 > 成员消息 > 成员自述**。PM 每次收到回报都先核实事实源，再裁定。
