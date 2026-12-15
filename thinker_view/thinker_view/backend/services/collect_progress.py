"""`save_data.sh` stdout 进度解析（契约 §5.1）。

抽成纯函数便于单测：不依赖 docker、不访问文件系统。
解析依据的三行文案（不得擅自改动格式，改动需先通知架构师）：

    第 i / N 集
    [WARN] 第 i 集退出码 rc（抓取或保存失败）
    采集结束：成功 S / 失败 F（共 K 集），落盘在 ...

语义约定（契约 §5.1 / §8）：
- `done` = 已尝试集数。看到「第 i / N 集」时第 i 集刚开始，故 done = i - 1。
- 终态必须 `done = total`，否则进度停在 total-1（测试提出的可测性风险）。
- 连续 `PARSE_WARN_THRESHOLD` 行未匹配任何模式 → 告警，但不因此判任务失败。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

PARSE_WARN_THRESHOLD = 20

STEP_RE = re.compile(r"第\s*(\d+)\s*/\s*(\d+)\s*集")
FAIL_RE = re.compile(r"\[WARN\]\s*第\s*(\d+)\s*集")
SUMMARY_RE = re.compile(r"采集结束：成功\s*(\d+)\s*/\s*失败\s*(\d+)")


@dataclass
class CollectProgress:
    done: int = 0
    total: int = 0
    failed: int = 0
    stage: str = ""
    unmatched_run: int = 0
    parse_warned: bool = False
    succeeded: int = 0
    # 是否曾匹配到任意进度行。单集执行期间 pick_apple.py 会打上百行关节/轨迹日志，
    # 不能按"连续 N 行未匹配"判异常（实测会误报），只有"整轮从未匹配"才算解析失败。
    matched_any: bool = False

    @property
    def progress(self) -> float:
        if self.total <= 0:
            return -1.0
        return min(1.0, self.done / self.total)

    def finish(self, *, ok: bool) -> None:
        """进入终态时归一：done=total。`progress` 是 property，done==total 时自然为 1.0。"""
        if self.total > 0:
            self.done = self.total
        if ok:
            self.stage = self.stage or "采集完成"

    def as_counters(self) -> dict[str, int]:
        return {"done": self.done, "total": self.total, "failed": self.failed}


def apply_line(progress: CollectProgress, line: str) -> CollectProgress:
    """吃一行 stdout，原地更新并返回同一对象。返回是否匹配由 `progress.parse_warned` 间接体现。"""
    text = line.rstrip()

    match = STEP_RE.search(text)
    if match is not None:
        current = int(match.group(1))
        total = int(match.group(2))
        progress.total = total
        # 第 i 集刚开始 → 已完成 i-1
        progress.done = max(progress.done, current - 1)
        progress.stage = f"第 {current} / {total} 集"
        progress.unmatched_run = 0
        progress.matched_any = True
        return progress

    match = FAIL_RE.search(text)
    if match is not None:
        progress.failed += 1
        progress.stage = f"第 {match.group(1)} 集失败（抓空/放偏/零帧）"
        progress.unmatched_run = 0
        progress.matched_any = True
        return progress

    match = SUMMARY_RE.search(text)
    if match is not None:
        progress.succeeded = int(match.group(1))
        progress.failed = int(match.group(2))
        progress.done = progress.total
        progress.stage = f"采集结束：成功 {progress.succeeded} / 失败 {progress.failed}"
        progress.unmatched_run = 0
        progress.matched_any = True
        return progress

    progress.unmatched_run += 1
    if (
        progress.unmatched_run >= PARSE_WARN_THRESHOLD
        and not progress.matched_any
        and not progress.parse_warned
    ):
        progress.parse_warned = True
        progress.stage = "日志格式异常（进度解析失败）"
    return progress
