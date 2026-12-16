#!/usr/bin/env python3
"""协作文件的**追加式**写入器（表格行 / 段落）。

背景：多人（多会话/多角色）会并发写同一份 `沟通记录.md`、`对接日志.md`。
用整段替换（search/replace）需要唯一锚点，一旦他人先追加就会失配、写入失败；
而"只追加不修改"（workflow.md 红线 2）本身也不该依赖锚点。

用法：
    # 追加一行到"日期"表头的表格末尾（沟通记录 / 对接日志通用）
    python3 append_row.py dev_process/人员/前端开发/沟通记录.md \
        --anchor 日期 --row "| 2026-12-14 | 架构师 | 前端开发 | 主题 | 内容 | 结论 |"

    # 文件里有多个同表头表格时，默认取最后一个；要第一个就加 --first
    ... --anchor 日期 --first --row "..."

    # 不指定 anchor：落到文件最后一个表格块末尾
    python3 append_row.py <file> --row "| ... |"

    # 追加普通段落（非表格），落到文件末尾
    python3 append_row.py <file> --text "## 回填（2026-12-14）"

    # 只看会插到哪，不写
    ... --dry-run

特性：
- **幂等**：同名行（strip 后完全一致）已存在则跳过，退出码 0。
- **列数校验**：`--anchor` 指定表头时，新行列数必须与表头一致，否则拒写（退出码 4）。
- **不删不改**：只插入，不动任何已有行。
- 表格行自动落在目标表格的最后一个 `|` 行之后，不会跑到文件尾部的其它小节里。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROW_SEP = re.compile(r"^\|[\s:\-|]+\|\s*$")


def cells_of(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def is_row(line: str) -> bool:
    return line.strip().startswith("|")


def matches_anchor(line: str, anchor_cells: list[str]) -> bool:
    if not is_row(line) or ROW_SEP.match(line.strip()):
        return False
    cells = cells_of(line)
    return len(cells) >= len(anchor_cells) and cells[: len(anchor_cells)] == anchor_cells


def find_table(lines: list[str], anchor_cells: list[str] | None, first: bool) -> tuple[int | None, int | None]:
    """返回 (表头索引, 表格末行索引)。找不到 anchor 时用最后一个表格块。

    anchor 支持多格前缀匹配（`日期|留言人`），用于同一文件存在多个同首格表格的场景
    （沟通记录主表 vs 留言发出记录表，首格都叫"日期"）。
    """
    if anchor_cells is not None:
        hits = [i for i, line in enumerate(lines) if matches_anchor(line, anchor_cells)]
        if not hits:
            return None, None
        header = hits[0] if first else hits[-1]
    else:
        pipes = [i for i, line in enumerate(lines) if is_row(line)]
        if not pipes:
            return None, None
        # 取最后一个连续表格块的起始行作为表头
        start = pipes[0]
        for prev, cur in zip(pipes, pipes[1:]):
            if cur != prev + 1:
                start = cur
        header = start

    end = header
    while end + 1 < len(lines) and is_row(lines[end + 1]):
        end += 1
    return header, end


def main() -> int:
    ap = argparse.ArgumentParser(description="追加式写入协作文件（只插入，不改动已有内容）")
    ap.add_argument("file")
    ap.add_argument("--row", help="表格行，必须以 | 开头结尾")
    ap.add_argument("--text", help="普通段落文本（追加到文件末尾）")
    ap.add_argument(
        "--anchor",
        help="表头前缀，用 | 分隔多格以区分同首格表格，如 '日期|留言人' / '日期|方向' / '任务 ID'",
    )
    ap.add_argument("--first", action="store_true", help="有多个同表头表格时取第一个")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    path = Path(args.file).expanduser()
    if not path.is_file():
        print(f"[错误] 文件不存在: {path}", file=sys.stderr)
        return 2
    if bool(args.row) == bool(args.text):
        print("[错误] --row 与 --text 必须且只能给一个", file=sys.stderr)
        return 2

    raw = path.read_text(encoding="utf-8")
    lines = raw.splitlines()

    if args.row is not None:
        row = args.row.strip()
        if not (row.startswith("|") and row.endswith("|")):
            print("[错误] --row 必须以 | 开头并以 | 结尾", file=sys.stderr)
            return 2

        # 先定位表、再判幂等：否则"行已存在 + 锚点写错"会静默返回 0，
        # 调用方以为写进了指定表，实际锚点根本没匹配上。
        anchor_cells = (
            [c.strip() for c in args.anchor.split("|")] if args.anchor else None
        )
        header, end = find_table(lines, anchor_cells, args.first)
        if header is None:
            hint = ""
            heads = [
                " | ".join(cells_of(l)[:2])
                for l in lines
                if is_row(l) and not ROW_SEP.match(l.strip())
            ][:8]
            if heads:
                hint = "\n        可用表头前缀：" + "；".join(heads)
            print(f"[错误] 未找到 --anchor {args.anchor!r} 对应的表格{hint}", file=sys.stderr)
            return 3

        header_cells = cells_of(lines[header])
        row_cells = cells_of(row)
        if len(header_cells) != len(row_cells):
            print(
                f"[错误] 列数不匹配：表头 {len(header_cells)} 列，新行 {len(row_cells)} 列\n"
                f"        表头: {lines[header].strip()}",
                file=sys.stderr,
            )
            return 4

        if any(line.strip() == row for line in lines):
            print("[跳过] 该行已存在（幂等）")
            return 0

        insert_at = end + 1
        out = lines[:insert_at] + [row] + lines[insert_at:]
        where = f"第 {insert_at + 1} 行（表头在第 {header + 1} 行）"
    else:
        block = args.text.strip("\n")
        if block and "\n".join(lines).rstrip().endswith(block):
            print("[跳过] 该段落已在文件末尾（幂等）")
            return 0
        out = lines + ([""] if lines and lines[-1].strip() else []) + block.splitlines()
        where = f"文件末尾（第 {len(lines) + 1} 行起）"

    if args.dry_run:
        print(f"[dry-run] 将写入 {path} {where}")
        return 0

    path.write_text("\n".join(out).rstrip("\n") + "\n", encoding="utf-8")
    print(f"[已追加] {path} {where}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
