#!/usr/bin/env python3
"""团队协作巡检：比对上次水位，输出本岗位相关的增量事项。

用法：
    python3 inbox.py --role 算法开发          # 巡检（**推荐总是显式给岗位**）
    python3 inbox.py --role 算法开发 --commit # 巡检并把当前状态记为水位（收工前）
    python3 inbox.py --role 测试 --show-all   # 未分类全量输出新增行
    python3 inbox.py                          # 岗位来源退回 role.json（本机公共默认，仅应急）

角色来源优先级：--role > 环境变量 TEAM_ROLE > 同级目录 role.json > 报错列出可选岗位。
当来源是 role.json 时：**--commit 会被拒绝**（避免把水位记到别的岗位账上），需显式 --role。

输出分区：⓪ 更正/作废行（旧结论作废，优先读）→ ① 需我行动 → ② 本岗留言 → ③ 看板我的条目
→ ④ 对接与他岗 → ⑤ 文档升版。水位按 `state/<岗位>.json` 独立存放。

只读，不修改 dev_process 下任何文件。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
STATE_DIR = SKILL_DIR / "state"
ROW_SEP = re.compile(r"^\|[\s:\-|]+\|\s*$")
HEADER_FIRST_CELLS = {"日期", "任务 id", "任务 ID", "方法", "用例", "文件", "组", "#", "项", "编号", "版本"}
ACTION_HINTS = (
    "待确认", "待回填", "待回应", "待裁定", "请回复", "请回填", "请确认",
    "待验收", "阻塞", "冲突", "更正", "以本条为准",
)
# 更正类行：旧结论作废，必须优先重读（SKILL.md 第 1 步的"人工确认四件事"之一，这里做自动化提示）
# 只收强信号词："作废"常出现在状态描述里（"旧编号作废"），会造成整屏噪声，故不收。
CORRECTION_HINTS = ("更正", "以本条为准", "撤回", "误判", "复核后确认")

# 岗位差异：PM 需要全局视角（所有他岗记录都要看），执行岗只看与自己相关的。
ROLE_PROFILES = {
    "PM": {"slug": "pm", "sweep_all": True},
    "产品经理": {"slug": "pm", "sweep_all": True},
    "架构师": {"slug": "architect", "sweep_all": False},
    "前端开发": {"slug": "frontend", "sweep_all": False},
    "算法开发": {"slug": "algorithm", "sweep_all": False},
    "测试": {"slug": "test", "sweep_all": False},
}


def sha1(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def find_workspace_root() -> Path:
    return SKILL_DIR.parent.parent.parent  # <ws>/.codebuddy/skills/<skill>


def discover_role(explicit: str | None) -> tuple[str | None, str]:
    """返回 (岗位, 来源)。来源用于区分"本次会话声明"与"本机公共默认"。

    多岗位共用一台机器时 role.json 只有一个值，可能是别的岗位留下的；
    以它为来源执行 --commit 会把水位记到别人的账上，因此要单独标记。
    """
    if explicit:
        return explicit, "--role"
    env = os.environ.get("TEAM_ROLE")
    if env:
        return env, "TEAM_ROLE"
    cfg = SKILL_DIR / "role.json"
    if cfg.exists():
        try:
            return json.loads(cfg.read_text(encoding="utf-8")).get("role"), "role.json"
        except json.JSONDecodeError:
            return None, "role.json(解析失败)"
    return None, "未找到"


def list_roles(root: Path) -> list[str]:
    people = root / "人员"
    return [d.name for d in sorted(people.iterdir()) if d.is_dir()] if people.is_dir() else []


def watched_files(root: Path, role: str) -> list[Path]:
    files: list[Path] = [
        root / "工作安排" / "任务看板.md",
        root / "对接记录" / "对接日志.md",
        root / "进度汇报" / "当前状态.md",
        root / "进度汇报" / "团队协作流程与下一步安排.md",
        root / "规划" / "路线图.md",
        root / "规划" / "需求池.md",
    ]
    own = root / "人员" / role
    if own.is_dir():
        files += sorted(own.glob("*.md"))
    for d in sorted((root / "人员").iterdir()) if (root / "人员").is_dir() else []:
        if not d.is_dir() or d.name == role:
            continue
        # 他岗沟通记录 + 他岗留言文件。后者不可漏：我在对方目录留的言，
        # 对方常在同一个 <我>留言.md 里追加答复，只扫沟通记录会看不到。
        for p in sorted(d.glob("*.md")):
            if p.name == "沟通记录.md" or "留言" in p.name:
                files.append(p)
    for sub in ("文档/架构设计", "文档/产品需求", "文档/测试", "团队与规则"):
        base = root / sub
        if base.is_dir():
            files += sorted(base.glob("*.md"))
    seen, out = set(), []
    for f in files:
        if f.exists() and f not in seen:
            seen.add(f)
            out.append(f)
    return out


def table_rows(path: Path) -> list[tuple[int, str, list[str]]]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    rows = []
    for lineno, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if not s.startswith("|") or ROW_SEP.match(s):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) < 2:
            continue
        rows.append((lineno, s, cells))
    return rows


def is_header(cells: list[str]) -> bool:
    return cells[0].lower() in {c.lower() for c in HEADER_FIRST_CELLS}


def doc_head(path: Path) -> tuple[str, str]:
    """返回 (头部指纹, 版本描述)。用于识别契约/文档升版。"""
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()[:10]
    except OSError:
        return "", ""
    head = sha1("\n".join(lines))
    desc = ""
    for line in lines:
        if re.search(r"(v\d+\.\d+|生效|作废|状态)", line) and line.strip().startswith(">"):
            desc = line.strip().lstrip("> ").strip()
            break
    return head, desc


def load_state(path: Path, root_key: str) -> dict | None:
    """读取水位。文件损坏或不属于当前 root 一律当作"无水位"（重建基线），
    避免跨仓库/跨夹具继承别人的行哈希，产出假增量与假升版。"""
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        print(f"[警告] 水位文件损坏，按基线重建：{path}", file=sys.stderr)
        return None
    if data.get("root") != root_key:
        return None
    return data


def migrate_legacy_state(legacy: Path, root: Path, root_key: str) -> dict | None:
    """旧版水位（state/<岗位>.json，无 root 字段）只允许被默认仓库继承。

    显式 --root（夹具、别的仓库）绝不继承，否则会把生产水位当成自己的。
    """
    if not legacy.exists():
        return None
    default_root = (find_workspace_root() / "dev_process").resolve()
    if root.resolve() != default_root:
        return None
    try:
        data = json.loads(legacy.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    data["root"] = root_key
    print(f"[提示] 继承旧版水位 {legacy.name}（默认仓库）；下次 --commit 写入新文件", file=sys.stderr)
    return data


def classify(rel: Path, cells: list[str], role: str) -> str:
    if rel.parts[0] == "人员" and len(rel.parts) > 2 and rel.parts[1] == role:
        if rel.name in ("当前工作与进度.md", "工作进度.md"):
            return "self"  # 自己的进度文件不算"新消息"
        if "留言" in rel.name:
            return "他人留言"
        if "沟通记录" in rel.name:
            return "本岗沟通"
        return "本岗"
    if rel.name == "任务看板.md":
        return "看板"
    if rel.name == "对接日志.md":
        return "对接"
    if rel.name == "沟通记录.md":
        return "他岗沟通"
    if "留言" in rel.name:
        # 只有"<我>留言.md"是我发的、对方可能在其中追加答复 → 全量提示；
        # 别人之间的留言文件按他岗沟通处理（含我的名字才提），否则会刷屏。
        return "我的留言文件" if rel.stem == f"{role}留言" else "他岗沟通"
    return "其他"


def main() -> int:
    ap = argparse.ArgumentParser(description="团队协作巡检（只读）")
    ap.add_argument("--role")
    ap.add_argument("--root", help="dev_process 目录")
    ap.add_argument("--commit", action="store_true", help="记录水位")
    ap.add_argument("--show-all", action="store_true")
    args = ap.parse_args()

    root = Path(args.root).expanduser() if args.root else find_workspace_root() / "dev_process"
    if not root.is_dir():
        print(f"[错误] 找不到 dev_process：{root}", file=sys.stderr)
        return 2

    role, role_source = discover_role(args.role)
    roles = list_roles(root)
    if not role:
        print("[需要角色] 无法确定当前岗位。可选：" + "、".join(roles), file=sys.stderr)
        print("  设定方式：--role <岗位> / 环境变量 TEAM_ROLE / role.json", file=sys.stderr)
        return 3
    if role not in roles:
        print(f"[错误] 岗位 '{role}' 不在 人员/ 下。可选：{'、'.join(roles)}", file=sys.stderr)
        return 3

    STATE_DIR.mkdir(parents=True, exist_ok=True)
    root_key = str(root.resolve())
    root_id = sha1(root_key)[:8]
    state_path = STATE_DIR / f"{role}-{root_id}.json"
    state = load_state(state_path, root_key)
    if state is None:
        state = migrate_legacy_state(STATE_DIR / f"{role}.json", root, root_key)
    baseline = state is None

    profile = ROLE_PROFILES.get(role, {"slug": None, "sweep_all": False})
    sweep_all = profile["sweep_all"]

    new_rows: list[dict] = []
    version_bumps: list[dict] = []
    new_state: dict = {
        "role": role,
        "root": root_key,
        "updated": datetime.now().isoformat(timespec="seconds"),
        "files": {},
    }

    for path in watched_files(root, role):
        rel = path.relative_to(root)
        head, desc = doc_head(path)
        rows = table_rows(path)
        prev = (state or {}).get("files", {}).get(str(rel), {})
        prev_rows = set(prev.get("rows", []))
        cur_rows: list[str] = []
        for lineno, text, cells in rows:
            h = sha1(text)
            cur_rows.append(h)
            if is_header(cells):
                continue
            if h in prev_rows:
                continue
            kind = classify(rel, cells, role)
            if kind == "self":
                continue
            # 更正行不受"与我无关"过滤：旧结论作废，必须让我看到
            is_correction = any(k in text for k in CORRECTION_HINTS)
            if (
                not is_correction
                and kind in ("他岗沟通", "对接")
                and not sweep_all
                and role not in text
                and "待确认" not in text
            ):
                continue  # 与我无关的记录不打扰（PM 除外：需全局视角）
            # 注意 "他岗留言" 不过滤：那是我留在对方目录的文件，对方常在其中追加答复
            new_rows.append({"file": str(rel), "line": lineno, "text": text, "cells": cells, "kind": kind})
        if prev and head != prev.get("head") and desc:
            version_bumps.append({"file": str(rel), "desc": desc})
        new_state["files"][str(rel)] = {"rows": cur_rows[-800:], "head": head}

    mine = [r for r in new_rows if r["kind"] in ("本岗", "本岗沟通", "他人留言")]
    board = [r for r in new_rows if r["kind"] == "看板" and role in r["text"]]
    cross = [r for r in new_rows if r["kind"] in ("对接", "他岗沟通", "我的留言文件")]
    _shown = {(r["file"], r["line"]) for r in mine + board}
    cross = [r for r in cross if (r["file"], r["line"]) not in _shown]  # 已在 ②③ 出现的不重复列
    other = [r for r in new_rows if r["kind"] == "其他"]
    actions = [
        r for r in new_rows
        if role in r["text"] and any(k in r["text"] for k in ACTION_HINTS)
    ]
    # 更正 / 作废行：优先于一切增量展示（旧结论必须作废重读）
    # 排除本岗文件里的自我记录，只保留他岗发出的更正。
    corrections = [
        r for r in new_rows
        if any(k in r["text"] for k in CORRECTION_HINTS)
        and not r["file"].startswith(f"人员/{role}/")
    ]
    # ⓪ 独占：更正行不再重复出现在 ①②③④，避免同一条消息占四屏
    _corr = {(r["file"], r["line"]) for r in corrections}
    actions = [r for r in actions if (r["file"], r["line"]) not in _corr]
    mine = [r for r in mine if (r["file"], r["line"]) not in _corr]
    board = [r for r in board if (r["file"], r["line"]) not in _corr]
    cross = [r for r in cross if (r["file"], r["line"]) not in _corr]

    def dump(title: str, items: list[dict], limit: int = 12) -> None:
        print(f"\n{title}（{len(items)}）")
        for r in items[:limit]:
            print(f"  - {r['file']}:{r['line']}  {r['text'][:180]}")
        if len(items) > limit:
            print(f"  … 其余 {len(items) - limit} 条（--show-all 查看）")

    print(f"[岗位] {role}（来源 {role_source}）    [水位] {'首次运行（建立基线）' if baseline else state['updated']}")
    print(f"[扫描] {len(new_state['files'])} 个文件    [水位文件] state/{state_path.name}")
    if role_source == "role.json":
        print(
            "  [警告] 岗位取自 role.json（本机公共默认，可能是别的岗位留下的）。"
            "多岗位共用一台机器时请显式 `--role <岗位>` 或设 TEAM_ROLE；否则 --commit 会被拒绝。"
        )

    if corrections:
        dump("⓪ 更正/作废行（旧结论作废，先读这些）", corrections, limit=10)

    if baseline:
        print(f"\n[基线] 已扫描 {len(new_state['files'])} 个文件并记录水位；下次只报增量。")
        print(f"[存量] 需我行动 {len(actions)} / 本岗记录 {len(mine)} / 看板我的条目 {len(board)} / 对接与他岗 {len(cross)}")
        dump("① 存量中需我行动的（先处理这些）", actions, limit=10)
        if args.show_all:
            dump("② 存量本岗记录", mine, limit=80)
            dump("③ 存量看板条目", board, limit=40)
            dump("④ 存量对接与他岗", cross, limit=80)
    else:
        dump("① 需我行动（我的条目含待确认/待回填/待裁定/阻塞等）", actions)
        dump("② 本岗新留言 / 新增记录", mine)
        dump("③ 我的看板条目变化", board)
        dump("④ 对接日志 / 他岗涉及我的记录", cross)
    if version_bumps:
        print(f"\n⑤ 文档版本/头部变化（{len(version_bumps)}）——升版或改写，必须重读后再引用")
        for v in version_bumps:
            print(f"  - {v['file']}  {v['desc'][:140]}")
    if args.show_all and other:
        dump("⑥ 其余动态", other, limit=50)

    if not any([actions, mine, board, cross, version_bumps, corrections]):
        print("\n[结论] 无新增事项。可直接进入本岗任务执行，或 --commit 后收工。")

    if profile["slug"]:
        print(f"\n[本岗 playbook] references/roles/{profile['slug']}.md —— 按其中的巡检重点、起手动作与写回清单执行")

    if args.commit:
        if role_source == "role.json":
            print(
                "\n[拒绝记录水位] 岗位来源为 role.json（本机公共默认），写入会把水位记到该岗位账上，"
                f"可能让真正的「{role}」漏掉增量。请改用：python3 inbox.py --role {role} --commit"
            )
            return 4
        state_path.write_text(json.dumps(new_state, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n[水位已记录] {state_path}（岗位来源 {role_source}）")
    else:
        print("\n[提示] 本轮未记录水位；完成工作后执行 --commit，下次只看增量。")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except BrokenPipeError:  # `| head` 提前关闭管道时不打 traceback
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        raise SystemExit(0)
