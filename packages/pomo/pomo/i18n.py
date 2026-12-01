"""Built-in, dependency free translations (English by default, Chinese optional).

Everything user visible goes through :func:`tr`.  The Chinese strings in
``MESSAGES["zh"]`` are the only non-English text in the code base.

A language is selected by ``--lang {en,zh}``, the ``POMO_LANG`` environment
variable, or the ``lang`` row of the sqlite ``settings`` table (in that order);
:func:`tr` falls back to English (and then to the key itself) so a missing
translation can never crash a command.
"""

from __future__ import annotations

import os
import unicodedata
from typing import Mapping

DEFAULT_LANG = "en"
LANGUAGES = ("en", "zh")

MESSAGES: Mapping[str, Mapping[str, str]] = {
    "en": {
        # ---------------------------------------------------------- argparse
        "app.description": (
            "pomo - a command line pomodoro timer: background timing, "
            "click-to-dismiss popups, sqlite tracking and statistics."
        ),
        "app.epilog": """examples:
  pomo                       show the running pomo or flow (if any) + recent records
                             (settings status_days; default: today only)
  pomo 25                    start a 25 minute pomo (background timer)
  pomo 90m -t study -m "review"  90 minutes with tag and mark
  pomo 1.5h                  durations accept h / m right after the number
  pomo -f                    start an open-ended flow (stop it with pomo -k)
  pomo -k                    terminate the running pomo / stop a flow (asks first)
  pomo -c                    pick a recent pomo and print `pomo <mins> -t ... -m ...`
  pomo -l                    last week, grouped by tag
  pomo -l 2w                 last two weeks, grouped by tag
  pomo -l 1m                 last month
  pomo -l 2,s                two weeks or more: also print the days hourly
                             histogram, grouped by state
  pomo -l 2,s,f              also list not counted (done=0) tasks
  pomo -l 2w,p               pick one record from the last two weeks (tag/mark search)
  pomo -s workday            switch state (workday/weekend/holiday/vacation)
  pomo -s                    show the current state and recent switches
  pomo --db-path             print the sqlite database path
  pomo --lang zh             Chinese UI (default: en)

The database lives at ~/Library/Application Support/pomo/pomo.db (macOS) or
$XDG_DATA_HOME/pomo/pomo.db; override it with POMO_DB. It is never committed.
Tunables (status_days, lookup_days, initial_state, ...) are rows of the
settings table; see the README for the full list.""",
        "help.duration": "pomo length, minutes by default, also 90m / 1.5h",
        "help.flow": "start an open-ended flow (stop it with -k)",
        "help.mark": "free form note; updates the running session when no duration is given",
        "help.tag": "category tag; updates the running session when no duration is given",
        "help.kill": "stop the running session (done/discard)",
        "help.command": "pick a recent pomo with fzf and print the command that repeats it",
        "help.lookup": "summary stats, e.g. 2w / 1m / 2,s / 2,s,f / 2w,p (s=group by state, f=list not counted, p=pick with fzf)",
        "help.state": "switch state: workday / weekend / holiday / vacation; without a value, show it",
        "help.lang": "UI language: en (default) or zh",
        "help.db_path": "print the sqlite database path and exit",
        # ------------------------------------------------------------ errors
        "error.exclusive": "-k / -c / -l / -s cannot be combined",
        "error.duration_with_actions": "a duration cannot be combined with -k / -c / -l / -s",
        "error.flow_with_duration": "-f / --flow cannot be combined with a duration",
        "error.flow_with_actions": "-f / --flow cannot be combined with -k / -c / -l / -s",
        "error.meta_with_actions": "-t / -m cannot be combined with -k / -c / -l / -s",
        "error.db_open": "pomo: cannot open database {path}: {error}",
        "error.cancelled": "pomo: cancelled",
        "duration.empty": "a duration is required",
        "duration.invalid": "cannot parse duration {text!r} (examples: 25 / 90m / 1.5h / 1h30m)",
        "duration.positive": "the duration must be greater than 0",
        "duration.too_long": "the duration cannot exceed {hours:g} hours",
        "lookup.invalid": "cannot parse lookup token {token!r} (examples: 2 / 2w / 1m / 2,s / 2,s,f)",
        "lookup.range": "the lookup range must be greater than 0",
        "state.unknown": "unknown state {state!r}, choose from: {states}",
        # ------------------------------------------------------------ states
        "state.label.workday": "work day",
        "state.label.weekend": "weekend",
        "state.label.holiday": "public holiday",
        "state.label.vacation": "vacation",
        "state.line": "state  {state}{since}",
        "state.since": " (since {at})",
        "state.default": " (default)",
        # ------------------------------------------------------------ status
        "status.no_running": "no pomo or flow is running. Start one with `pomo 25` or `pomo -f`.",
        "today.header": "today {date} ({count} records)",
        "today.header_one": "today {date} (1 record)",
        "today.empty": "  no session recorded today",
        "today.summary": "{header}, {done} done, {mins} in total",
        "today.flow_running": "flow in progress, {elapsed:.1f}m elapsed",
        "today.flow_unfinished": "flow, not stopped",
        "days.header": "{date} ({count} records)",
        "days.header_one": "{date} (1 record)",
        "days.empty": "  no session recorded",
        "days.summary": "{header}, {done} done, {mins} in total",
        "days.total": "last {days:g} days: {count} records, {done} done, {mins} in total",
        # ----------------------------------------------------------- running
        "running.header": "running pomo",
        "running.flow_header": "running flow",
        "running.target": "target",
        "running.elapsed": "elapsed",
        "running.remaining": "remaining",
        "running.started": "started",
        "running.progress": "progress",
        "running.target_value": "{short} ({exact:g} min)",
        "running.elapsed_value": "{value:.1f} min",
        # ------------------------------------------------------------- start
        "start.header": "✓ pomo started",
        "start.flow_header": "✓ flow started",
        "start.duplicate": "a pomo or flow is already running, nothing started:",
        "start.started": "started",
        "start.target": "target",
        "start.end": "ends at",
        "start.pid_hint": "(background timer; a Done/Discard popup appears when it finishes)",
        "start.flow_pid_hint": "(background flow; stop it with `pomo -k`)",
        "start.pid_value": "{pid} {hint}",
        # -------------------------------------------------------------- kill
        "kill.none": "no pomo or flow is running.",
        "update.done": "updated the running session",
        "update.none": "no session is running; add a duration to start one first.",
        "kill.confirm": "Stop this session? [y=done/n=discard/Enter=cancel]",
        "kill.cancelled": "cancelled, nothing was stopped.",
        "kill.done": "ended after {elapsed:.0f} min, recorded as done",
        "kill.discarded": "ended after {elapsed:.0f} min, discarded (not counted)",
        # ----------------------------------------------------------- command
        "command.header": "Enter: build a runnable pomo command | Esc: cancel",
        "command.header_pick": "Enter: build a command | type to fuzzy search tag/mark | Esc: cancel",
        "command.fzf_missing": "fzf not found; install fzf to use -c",
        "command.empty": "no pomo records in the last {days:g} days",
        "command.flow": "flow",
        # ------------------------------------------------------------- state
        "state.blocked": "a pomo or flow is running, cannot switch state:",
        "state.history": "recent switches:",
        "state.history.none": "no state switches recorded yet.",
        "state.unchanged": "state unchanged: {state}{since}, nothing written",
        "state.switched": "state switched: {previous} -> {state} ({at})",
        # ------------------------------------------------------------ lookup
        "lookup.title": "pomo summary - last {days:g} days ({start} ~ {end})",
        "lookup.covered": "  (folded {n} newly finished records into the days table)",
        "lookup.by": "by {kind}",
        "summary.col.count": "count",
        "summary.col.total": "total",
        "summary.col.average": "avg",
        "summary.col.share": "share",
        "summary.col.bar": "bar",
        "summary.total": "TOTAL",
        "summary.none": "  no finished session in the last {days:g} days",
        "summary.no_tag": "(no tag)",
        "unfinished.title": "not counted sessions",
        "unfinished.none": "  no not counted sessions in this window",
        "unfinished.summary": (
            "not counted sessions ({n} records, {mins} recorded in total, "
            "excluded from the summary above)"
        ),
        "unfinished.summary_one": (
            "not counted session ({n} record, {mins} recorded, "
            "excluded from the summary above)"
        ),
        "unfinished.in_progress": "in progress {elapsed:.1f}/{target}",
        "unfinished.not_completed": "not counted",
        "unfinished.flow_in_progress": "flow in progress {elapsed:.1f}m",
        "unfinished.flow_not_stopped": "flow, not stopped",
        "unfinished.flow_label": "flow",
        "hist.none": "  no data in the days table for this window",
        "hist.title.hour": "  days distribution ({first} ~ {last}, by natural hour)",
        "hist.title.state": "  days distribution ({first} ~ {last}, by natural hour x state)",
        # ------------------------------------------------------------- timer
        "timer.started": "timer started id={id} minutes={mins} end={end}",
        "timer.flow_started": "flow started id={id}; stop it with pomo -k",
        "timer.missing": "pomo {id} not found, timer exits",
        "timer.recorded": "pomo {id} recorded (done={done})",
        "notify.title": "pomo finished - {mins}",
        "notify.head": "Your {mins} pomo has finished",
        "notify.no_meta": "(no tag / mark)",
        "notify.started": "started at {at}",
        "notify.hint": "Done counts the actual minutes; Discard skips this record.",
        "notify.button": "Done",
        "notify.discard": "Discard",
        "notify.unavailable": "notifier unavailable -> {problem}",
        "notify.result": "notification returned choice={choice} backend={backend}",
    },
    "zh": {
        # ---------------------------------------------------------- argparse
        "app.description": "pomo —— 命令行番茄钟：后台计时、桌面弹窗确认、sqlite 记账与统计。",
        "app.epilog": """示例:
  pomo                      查看正在运行的 pomo 或 flow（若有）+ 最近 N 天记录
                            （settings.status_days，默认仅今天）
  pomo 25                   开始一个 25 分钟的番茄（后台计时）
  pomo 90m -t study -m "复习"   90 分钟，带 tag 和 mark
  pomo 1.5h                 时长支持 h / m，直接跟在数字后面
  pomo -f                   开始一个不预设时长的 flow（用 -k 结束）
  pomo -k                   终止正在运行的 pomo，或结束 flow（会先询问）
  pomo -c                   用 fzf 选一条最近的记录，生成 `pomo <时长> -t ... -m ...` 命令
  pomo -l                   最近一周，按 tag 汇总
  pomo -l 2w                最近两周，按 tag 汇总
  pomo -l 1m                最近一个月
  pomo -l 2,s               两周及以上：额外输出 days 小时段直方图，并按 state 汇总
  pomo -l 2,s,f             再附带列出未计入（done=0）的记录
  pomo -l 2w,p              用 fzf 从最近两周里挑一条记录（按 tag/mark 模糊搜索）
  pomo -s workday           切换状态（workday/weekend/holiday/vacation）
  pomo -s                   查看当前状态与最近的状态切换
  pomo --db-path            打印 sqlite 数据库路径（方便 sqlite3 直接打开）
  pomo --lang zh            切换中文界面（默认 en）

数据库默认位于 ~/Library/Application Support/pomo/pomo.db（macOS）
或 $XDG_DATA_HOME/pomo/pomo.db，可用 POMO_DB 覆盖；数据库文件不进入 git。
所有可调参数（status_days、lookup_days、initial_state 等）都是 settings 表里的一行，
完整清单见 README。""",
        "help.duration": "番茄时长，默认单位分钟，也可用 90m / 1.5h",
        "help.flow": "开始一个不预设时长的 flow（用 -k 结束）",
        "help.mark": "备注；不给时长时更新正在运行的会话",
        "help.tag": "分类标签；不给时长时更新正在运行的会话",
        "help.kill": "结束当前会话（完成/放弃）",
        "help.command": "用 fzf 挑选最近的一条记录，生成可执行的 pomo 命令",
        "help.lookup": "汇总统计，如 2w / 1m / 2,s / 2,s,f / 2w,p（s=按 state 汇总，f=列出未计入，p=fzf 挑选）",
        "help.state": "切换状态: workday / weekend / holiday / vacation；不带值则查看当前状态",
        "help.lang": "界面语言: en（默认）或 zh",
        "help.db_path": "打印 sqlite 数据库路径后退出",
        # ------------------------------------------------------------ errors
        "error.exclusive": "-k / -c / -l / -s 不能同时使用",
        "error.duration_with_actions": "时长参数不能与 -k / -c / -l / -s 混用",
        "error.flow_with_duration": "-f / --flow 不能和时长参数一起使用",
        "error.flow_with_actions": "-f / --flow 不能和 -k / -c / -l / -s 一起使用",
        "error.meta_with_actions": "-t / -m 不能和 -k / -c / -l / -s 一起使用",
        "error.db_open": "pomo: 无法打开数据库 {path}: {error}",
        "error.cancelled": "pomo: 操作已取消",
        "duration.empty": "时长不能为空",
        "duration.invalid": "无法解析时长 {text!r}（示例: 25 / 90m / 1.5h / 1h30m）",
        "duration.positive": "时长必须大于 0",
        "duration.too_long": "时长不能超过 {hours:g} 小时",
        "lookup.invalid": "无法解析 lookup 参数 {token!r}（示例: 2 / 2w / 1m / 2,s / 2,s,f）",
        "lookup.range": "lookup 的时间范围必须大于 0",
        "state.unknown": "未知状态 {state!r}，可选: {states}",
        # ------------------------------------------------------------ states
        "state.label.workday": "工作日",
        "state.label.weekend": "周末",
        "state.label.holiday": "公共假期",
        "state.label.vacation": "休假/度假",
        "state.line": "当前状态  {state} · {label}{since}",
        "state.since": "（{at} 起）",
        "state.default": "（默认）",
        # ------------------------------------------------------------ status
        "status.no_running": "当前没有正在运行的 pomo 或 flow。用 `pomo 25` 开始番茄，或 `pomo -f` 开始 flow。",
        "today.header": "今日记录 {date}（{count} 条）",
        "today.header_one": "今日记录 {date}（1 条）",
        "today.empty": "  今天还没有记录",
        "today.summary": "{header}，已完成 {done} 条，共 {mins}",
        "today.flow_running": "flow 进行中，已过去 {elapsed:.1f} 分钟",
        "today.flow_unfinished": "flow，未正常结束",
        "days.header": "{date}（{count} 条记录）",
        "days.header_one": "{date}（1 条记录）",
        "days.empty": "  当天没有记录",
        "days.summary": "{header}，已完成 {done} 条，共 {mins}",
        "days.total": "最近 {days:g} 天：共 {count} 条记录，已完成 {done} 条，计 {mins}",
        # ----------------------------------------------------------- running
        "running.header": "正在运行的 pomo",
        "running.flow_header": "正在运行的 flow",
        "running.target": "目标时长",
        "running.elapsed": "已经走过",
        "running.remaining": "剩余",
        "running.started": "开始于",
        "running.progress": "进度",
        "running.target_value": "{short}（{exact:g} 分钟）",
        "running.elapsed_value": "{value:.1f} 分钟",
        # ------------------------------------------------------------- start
        "start.header": "✓ pomo 已开始",
        "start.flow_header": "✓ flow 已开始",
        "start.duplicate": "已有 pomo 或 flow 在运行，本次未启动：",
        "start.started": "开始于",
        "start.target": "目标时长",
        "start.end": "结束时间",
        "start.pid_hint": "（后台计时，结束时会弹出完成/放弃窗口）",
        "start.flow_pid_hint": "（后台 flow，用 `pomo -k` 结束）",
        "start.pid_value": "{pid}{hint}",
        # -------------------------------------------------------------- kill
        "kill.none": "没有正在运行的 pomo 或 flow。",
        "update.done": "已更新正在运行的会话",
        "update.none": "当前没有正在运行的会话；先带时长启动一个。",
        "kill.confirm": "结束当前会话？[y=完成/n=放弃/Enter=取消]",
        "kill.cancelled": "已取消，继续运行。",
        "kill.done": "已结束（实际 {elapsed:.0f} 分钟，记为完成）",
        "kill.discarded": "已结束（实际 {elapsed:.0f} 分钟，已放弃，不计入统计）",
        # ----------------------------------------------------------- command
        "command.header": "回车：生成可执行的 pomo 命令 | Esc：取消",
        "command.header_pick": "回车：生成命令 | 输入以模糊搜索 tag/mark | Esc：取消",
        "command.fzf_missing": "未找到 fzf；使用 -c 需要先安装 fzf",
        "command.empty": "最近 {days:g} 天没有 pomo 记录",
        "command.flow": "flow",
        # ------------------------------------------------------------- state
        "state.blocked": "pomo 或 flow 正在运行，无法切换状态：",
        "state.history": "最近的切换：",
        "state.history.none": "还没有任何状态切换记录。",
        "state.unchanged": "状态未变化：{state} - {label}{since}，未写入新的切换记录",
        "state.switched": "状态已切换：{previous} -> {state}（{at}）",
        # ------------------------------------------------------------ lookup
        "lookup.title": "pomo 汇总 · 最近 {days:g} 天（{start} ~ {end}）",
        "lookup.covered": "  （已把 {n} 条新完成的记录并入 days 表）",
        "lookup.by": "按 {kind} 统计",
        "summary.col.count": "次数",
        "summary.col.total": "总时长",
        "summary.col.average": "平均",
        "summary.col.share": "占比",
        "summary.col.bar": "分布",
        "summary.total": "合计",
        "summary.none": "  最近 {days:g} 天没有已完成的会话",
        "summary.no_tag": "(无 tag)",
        "unfinished.title": "未计入的会话",
        "unfinished.none": "  该时间段内没有未计入的会话",
        "unfinished.summary": "未计入的会话（{n} 条，记录合计 {mins}，不计入上面的汇总）",
        "unfinished.summary_one": "未计入的会话（1 条，记录 {mins}，不计入上面的汇总）",
        "unfinished.in_progress": "进行中 {elapsed:.1f}/{target}",
        "unfinished.not_completed": "未计入",
        "unfinished.flow_in_progress": "flow 进行中 {elapsed:.1f} 分钟",
        "unfinished.flow_not_stopped": "flow，未正常结束",
        "unfinished.flow_label": "flow",
        "hist.none": "  days 表在该时间段内没有数据",
        "hist.title.hour": "  days 分布（{first} ~ {last}，按自然小时段汇总）",
        "hist.title.state": "  days 分布（{first} ~ {last}，按自然小时段 × state 汇总）",
        # ------------------------------------------------------------- timer
        "timer.started": "计时器启动 id={id} 时长={mins} 结束={end}",
        "timer.flow_started": "flow 启动 id={id}；用 pomo -k 结束",
        "timer.missing": "pomo {id} 不存在，计时器退出",
        "timer.recorded": "pomo {id} 已记录（done={done}）",
        "notify.title": "pomo 完成 · {mins}",
        "notify.head": "本次番茄 {mins} 已结束",
        "notify.no_meta": "（未设置 tag / mark）",
        "notify.started": "开始于 {at}",
        "notify.hint": "「完成」按实际经过的分钟数记账；「放弃」不记录这条。",
        "notify.button": "完成",
        "notify.discard": "放弃",
        "notify.unavailable": "通知后端不可用 -> {problem}",
        "notify.result": "通知返回 choice={choice} backend={backend}",
    },
}

_LANG = DEFAULT_LANG


# --------------------------------------------------------------------- state


def set_lang(lang: str) -> None:
    """Select the UI language, silently falling back to English."""
    global _LANG
    _LANG = lang if lang in MESSAGES else DEFAULT_LANG


def get_lang() -> str:
    return _LANG


def detect_lang(argv) -> str:
    """Pick the language before argparse runs (``--lang`` affects ``--help``).

    Priority: ``--lang`` > ``POMO_LANG`` > settings ``lang`` > English.  The
    settings row is read without creating the database; other values mean
    "auto".
    """
    for index, arg in enumerate(argv):
        if arg == "--lang" and index + 1 < len(argv):
            return argv[index + 1]
        if arg.startswith("--lang="):
            return arg.split("=", 1)[1]
    env = os.environ.get("POMO_LANG")
    if env:
        return env
    from . import config

    stored = (config.peek("lang") or "auto").strip().lower()
    return stored if stored in LANGUAGES else DEFAULT_LANG


def tr(key: str, **kwargs) -> str:
    """Translate ``key`` and format it; unknown keys return the key itself."""
    table = MESSAGES.get(_LANG, MESSAGES[DEFAULT_LANG])
    template = table.get(key) or MESSAGES[DEFAULT_LANG].get(key) or key
    return template.format(**kwargs) if kwargs else template


def state_label(state: str) -> str:
    return tr(f"state.label.{state}")


def state_with_label(state: str) -> str:
    """``workday (work day)``; the bracketed label is dropped when redundant."""
    label = state_label(state)
    return state if label == state else f"{state} ({label})"


# ------------------------------------------------------------- text helpers


def display_width(text: str) -> int:
    """Width in terminal columns (CJK characters take two)."""
    return sum(2 if unicodedata.east_asian_width(char) in "WF" else 1 for char in text)


def pad(text: str, width: int, right: bool = False) -> str:
    fill = " " * max(0, width - display_width(text))
    return fill + text if right else text + fill
