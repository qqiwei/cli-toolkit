# pomo

[English](README.md) | **简体中文**

一个命令行**番茄钟**：固定时长番茄、后台计时、桌面完成/放弃弹窗、
sqlite 记账，以及按 tag / state / 作息小时段的统计。另外提供不预设时长的
`-f/--flow` 模式，适合 Flowtime 式的专注记录。

- Python 3.11+，唯一依赖是 `argcomplete`（仅用于 shell 补全；导入失败时补全自动关闭，其他功能不受影响）
- 数据只存在你本机的 sqlite 文件里，不进仓库、不上传

```
$ pomo 25 -t study -m "读第 3 章"
✓ pomo started
  target    25m
  ends at   2026-11-15 13:30:00
  tag       study
  mark      读第 3 章
  pid       22504 (background timer; a popup asks for a click when it finishes)
```

## 安装（用户）

PyPI 上的**发行包名**是 `pomo-timer`（`pomo` 这个名字已被占用），**命令名**仍然是 `pomo`：

```sh
pipx install --include-deps pomo-timer   # --include-deps: 同时暴露 argcomplete 的补全脚本
uv tool install --with-executables-from argcomplete pomo-timer
pip install --user pomo-timer    # 或者 pip（console scripts 默认都进 ~/.local/bin）
```

装好就能直接敲 `pomo`，它会把命令放到 pipx / pip 的 bin 目录（通常是 `~/.local/bin`，确保在 `PATH` 里）。

> 补全**不是必须的**，不配置也能正常使用。想要 TAB 补全的话，装完还需要按
> [shell 补全](#shell-补全可选需手动配置一次) 一节在 shell 配置里注册一次——
> **这一步安装程序不会替你做**。

```sh
pomo 25                  # 开始一个 25 分钟的番茄（先写库，再起后台计时进程）
pomo                     # 看正在跑的番茄/flow + 最近几天记录（settings status_days）
pomo -l                  # lookup_days 窗口（默认最近一周）按 tag 汇总
pomo -c                  # 用 fzf 选一条最近的记录，生成可执行命令（见下）
pomo -l 2w,p             # 从最近两周里挑一条，按 tag/mark 模糊搜索
pomo -l 2,s,f            # 两周、按 state、附带未计入的记录
```

升级 / 卸载（**数据不会被删**）：

```sh
pipx upgrade pomo-timer
pipx uninstall pomo-timer
```

## 配置（用户）

没有配置文件：行为由三个环境变量和 sqlite 里的 `settings` 表共同决定（所有可调参数都在
`settings` 表，不暴露 CLI 参数；`meta` 表只存运行态）。环境变量写进 `~/.zshrc` / `~/.bashrc` 之类的 shell 配置里：

| 变量 | 默认值 | 作用 |
| --- | --- | --- |
| `POMO_LANG` | `en` | 界面语言：`en` / `zh`；`--lang` 优先于它 |
| `POMO_DB` | 见下 | sqlite 文件的完整路径（优先级最高） |
| `POMO_DATA_DIR` | 见下 | 数据目录，存放 `pomo.db` 与 `pomo.log` |

数据库默认位置：

- macOS：`~/Library/Application Support/pomo/pomo.db`
- Linux：`$XDG_DATA_HOME/pomo/pomo.db`（一般是 `~/.local/share/pomo/pomo.db`）

```sh
export POMO_LANG=zh                                  # 中文界面
export POMO_DB="$HOME/pomo/work.db"                  # 换库（比如工作/个人分开）
pomo --db-path                                       # 看看现在用的是哪个文件
```

弹窗依赖：macOS 用系统自带的 `osascript`（无需额外安装）；Linux 需要通知服务
（`notify-send`，来自 libnotify）或 `zenity` 作为后备。都没有时番茄仍会计时、仍会写库，
只是提醒降级为日志。

### `settings` 表里的可调参数

所有可调参数都是 sqlite `settings` 表里的一行。第一次打开数据库时会自动写入默认值
（某一行被删掉后，下次运行也会补回默认值），所以参数始终可见、可直接用 sqlite3 修改，
pomo 不为它们提供 CLI 参数：

```sh
sqlite3 -header -column "$(pomo --db-path)" "SELECT key, value FROM settings ORDER BY key"
sqlite3 "$(pomo --db-path)" "UPDATE settings SET value = 3 WHERE key = 'status_days'"
```

| key | 默认 / 类型 / 合法范围 | 含义 |
| --- | --- | --- |
| `status_days` | `1` / int / 1–366 | 不带参数的 `pomo` 列出的自然日天数（含今天）。`1` 只显示今天，`3` 显示今天加前两天；天与天之间不插空行，今天在最上面。它直接读 `pomos`，会话一结束就能看到；没有记录的天也会保留表头。 |
| `initial_state` | `vacation` / 枚举：`workday` `weekend` `holiday` `vacation` | 第一次 `-s` 切换之前假定的状态。用于 `pomo -s`（不带值）以及 `-l ...,s` 对“首次切换之前开始的会话”的归类；填了非法值会回落到 `vacation`。 |
| `lookup_days` | `7` / float 天 / 0.1–3650 | `pomo -l` 不带范围参数时的默认窗口，单位天（7 = 一周）。显式写 `-l 2w` / `-l 1m` / `-l 2` 时仍以参数为准。 |
| `command_days` | `7` / int 天 / 1–366 | `pomo -c` 供选择的会话范围，单位自然日（含今天）。只决定选择器的窗口，不影响生成的命令本身。 |
| `histogram_min_days` | `14` / float 天 / 0–3650 | `pomo -l` 窗口达到这个天数时，额外打印按自然小时的 `days` 直方图（14 = 两周）。调小可以让更短的窗口也出直方图；直方图来自 `days` 这张懒缓存，`pomo -l` 会先补齐再打印。 |
| `lang` | `auto` / 枚举：`auto` `en` `zh` | 界面语言的兜底值。优先级：`--lang` > `POMO_LANG` > 本行 > `en`；`auto` 表示不在库里存偏好。它在 argparse 之前以只读方式读取，所以 `--help` 也会是正确语言。 |
| `max_duration_minutes` | `1440` / float 分钟 / 1–10080 | 允许的最长固定时长会话，单位分钟（1440 = 24 小时；上限 10080 = 一周）。超出的输入会被拒绝，错误信息里会带上当前上限。`-f` flow 没有目标时长，不受它限制。 |
| `poll_seconds` | `5` / float 秒 / 0.1–3600 | 后台计时进程的轮询粒度。运行中的 flow 每隔这么久查一次库来发现 `-k`；固定番茄的等待也按这个粒度切片，用于感知休眠/改时钟，因此弹窗最多可能晚一个粒度触发。调小更灵敏，但唤醒/查库更频繁。 |
| `kill_grace_seconds` | `3` / float 秒 / 0–60 | `pomo -k` 先给 runner 进程组发 SIGTERM，等这么久还没退出再发 SIGKILL。调大给弹窗/通知收尾更多时间，调小 `-k` 返回更快；记入统计的分钟数不受影响。 |
| `label_width` | `10` / int 终端列 / 0–40 | 运行中 / 启动信息面板左侧标签列的宽度；中文按双宽计算。调得过小时，值会贴到较长的标签上（标签本身不会被截断）。 |
| `progress_bar_width` | `24` / int 格 / 4–120 | 运行中番茄进度条的格数。只影响固定时长番茄（flow 没有进度条），旁边的百分比数字不变。 |
| `share_bar_width` | `18` / int 格 / 4–120 | `pomo -l` 汇总里每行占比条的格数。纯视觉参数，百分比和汇总数字不变。 |

“默认 / 类型 / 合法范围”列与 `pomo/config.py` 的校验一致：缺失、空值或非数字回落到默认值，
数字超出范围会被夹到区间内。
`--lang`、`POMO_LANG` 的优先级仍高于 `settings.lang`。`running_id` / `running_pid` 是运行态，
单独放在 `meta` 表里，不是配置；同时只允许一个会话，会话结束后这两行会消失。

例子——让不带参数的 `pomo` 显示最近三天：

```sh
sqlite3 "$(pomo --db-path)" "UPDATE settings SET value = 3 WHERE key = 'status_days'"
pomo
```

## shell 补全（可选，需手动配置一次）

`argcomplete` 会随包安装，但 **Python 的安装动作不会改你的 shell 配置**：`pipx install`
只把 `pomo` 放进 bin，而 TAB 补全必须在每个交互式 shell 启动时注册一次。所以除了安装，
每个用户都要做下面三步（一次性）：

**1. 安装时把 argcomplete 的注册命令也暴露出来**

```sh
pipx install --include-deps pomo-timer                 # pipx
uv tool install --with-executables-from argcomplete pomo-timer
pip install --user pomo-timer                          # pip --user 默认就会暴露
```

（`register-python-argcomplete` 不是 pomo 的代码，而是 argcomplete 自带的小命令；它不做补全，
只负责打印一段 shell 函数并把 `pomo` 注册给补全系统。pipx / uv 默认只暴露主包的可执行文件，
所以需要上面这两个 flag。）

**2. 确认它在 `PATH` 上**

```sh
command -v register-python-argcomplete
```

输出为空时，把它软链到 `PATH` 里的目录（脚本的 shebang 指向装 `pomo` 的那个 venv，所以补全
会用到同一个 Python 和同一份 argcomplete）：

```sh
ln -sf "$HOME/Library/Application Support/pipx/venvs/pomo-timer/bin/register-python-argcomplete" \
       ~/.local/bin/register-python-argcomplete
```

**3. 在 shell 启动文件里注册**

zsh（`~/.zshrc`；oh-my-zsh 用户放在 `source $ZSH/oh-my-zsh.sh` 之后，保证 `compinit` 已执行）：

```zsh
if command -v register-python-argcomplete >/dev/null 2>&1; then
  eval "$(register-python-argcomplete --shell zsh pomo)"
fi
```

bash（`~/.bashrc`）：

```sh
if command -v register-python-argcomplete >/dev/null 2>&1; then
  eval "$(register-python-argcomplete pomo)"
fi
```

fish（不需要改 rc，fish 会自动加载这个目录）：

```sh
mkdir -p ~/.config/fish/completions
register-python-argcomplete --shell fish pomo > ~/.config/fish/completions/pomo.fish
```

改完重开终端（或 `exec zsh` / `exec bash`），然后验证：

```sh
pomo -s <TAB>        # workday / weekend / holiday / vacation
pomo --lang <TAB>    # en / zh
```

说明：补全要求 `pomo` 是安装出来的可执行文件；`./bin/pomo` 这种直接跑源码的方式不会被
shell 当成 `pomo` 命令，所以没有补全。

能补的内容：

| 输入 | 建议 |
| --- | --- |
| `pomo <TAB>` | 常用时长 `25 / 50 / 90m / 1.5h / 1h30m ...` |
| `pomo -s <TAB>` | `workday / weekend / holiday / vacation` |
| `pomo -l <TAB>` | `2w / 1m / s / f / 2,s / 2,s,f ...`；逗号后只补还没用过的 `s`/`f` |
| `pomo -t <TAB>` | 数据库里已有的 tag |
| `pomo -m <TAB>` | 最近用过的 mark（最多 20 条） |

注意：补全要求 `pomo` 是安装出来的可执行文件（`pipx install --include-deps pomo-timer` 或
`pip install -e .`），`./bin/pomo` 这种直接跑源码的方式不会被 shell 当成 `pomo` 命令。

## 用法

| 命令 | 说明 |
| --- | --- |
| `pomo` | 显示正在运行的 pomo 或 flow（目标时长 / 已经走过 / tag / mark）＋ 最近 `status_days` 天的记录（默认仅今天） |
| `pomo 25` | 开始 25 分钟的番茄，默认单位是分钟 |
| `pomo 90m` / `pomo 1.5h` / `pomo 1h30m` | 时长可带单位 `h`、`m`（直接跟在数字后面） |
| `pomo 25 -t study -m "读第 3 章"` | 附加 tag 与 mark |
| `pomo -t study` | 不给时长时，更新正在运行会话的 tag |
| `pomo -m "读第 3 章"` | 更新正在运行会话的 mark |
| `pomo -f` / `pomo --flow` | 开始一个不预设时长的 flow；用 `pomo -k` 结束 |
| `pomo -k` | 先打印运行详情再询问：`y=完成`、`n=放弃`、Enter=取消。记录写入实际经过的分钟（四舍五入到整分钟）；`y` 计入统计（`done = 1`），`n` 保留记录但不计入（`done = 0`） |
| `pomo -c` | 用 fzf 从最近 `command_days` 天里选一条记录，打印可重复它的命令（配合下面的 zsh wrapper 可直接放到命令行） |
| `pomo -l` | 最近 `lookup_days` 天（默认一周）汇总，默认按 tag 聚类 |
| `pomo -l 2w` / `pomo -l 1m` | 最近 2 周 / 最近 1 个月（`m` = month，`w` = week） |
| `pomo -l 2,s` | 时间段 ≥ `histogram_min_days`（默认 2 周）时输出 `days` 小时段直方图，并按 state 归类汇总 |
| `pomo -l 2,s,f` | 额外列出未计入（`done = 0`）的记录；不加 `f` 时默认不展示 |
| `pomo -l 2w,p` | 用 fzf 从最近两周里挑一条记录；查询只匹配 tag 和 mark，`s` 不生效。回车打印和 `-c` 相同形式的命令 |
| `pomo -s workday` | 切换状态：`workday` / `weekend` / `holiday` / `vacation` |
| `pomo -s` | 查看当前状态和最近的状态切换 |
| `pomo --db-path` | 打印 sqlite 数据库路径（配合 `sqlite3 "$(pomo --db-path)"`） |
| `pomo --lang zh` | 切换中文界面（默认英文 `en`，也可用 `POMO_LANG=zh`） |

### 挑选历史记录（`pomo -c` / `pomo -l ...,p`）

`pomo -c` 和 `pomo -l ...,p` 都需要 `fzf`（在 `PATH` 里）。`pomo -c` 用 fzf 列出最近 `command_days` 个自然日
（默认 7 天）的会话；回车后，选中的记录会被组装成一条可重复它的命令：

```console
$ pomo -c
pomo 25 -t dev -m 'ai-search cli'
```

Esc / Ctrl-C 取消。尚未记录分钟数的运行中 flow 会生成 `pomo -f ...`；`done = 0` 的记录
（运行中、已放弃、未正常结束）保留其实际分钟数；含空格、引号的 tag/mark 会自动做 shell 转义。

`pomo -l <范围>,p` 是带范围的版本：窗口来自 `-l`（默认 `lookup_days`）而不是
`command_days`，fzf 查询只匹配 **tag 和 mark**；`s`（按 state 汇总）和 `f` 在这个模式下
不生效。回车打印的命令和 `-c` 相同。

普通程序无法直接写父 shell 的输入缓冲区，所以单独运行时 `pomo -c`（以及 `pomo -l ...,p`）
只是把命令打印出来。
要让它**把命令放到命令行上**等你编辑，把下面的 wrapper 加到 `~/.zshrc`（补全配置之后），
再开一个新 shell：

```zsh
_pomo_picks() {
  local arg prev=""
  for arg in "$@"; do
    case "$arg" in
      -c|--command) return 0 ;;
      -l|--lookup) prev="$arg"; continue ;;
      --lookup=*) [[ ",${arg#--lookup=}," == *,p,* ]] && return 0 ;;
      -l?*) [[ ",${arg#-l}," == *,p,* ]] && return 0 ;;
    esac
    if [[ "$prev" == "-l" || "$prev" == "--lookup" ]]; then
      [[ ",$arg," == *,p,* ]] && return 0
      prev=""
    fi
  done
  return 1
}

pomo() {
  if [[ -o interactive && -t 1 ]] && _pomo_picks "$@"; then
    local picked
    picked=$(command pomo "$@") || return
    [[ -n "$picked" ]] && print -z -- "$picked"
    return 0
  fi
  command pomo "$@"
}
```

`print -z` 会把文本压入 zsh 的编辑缓冲区（光标在末尾），你可以先改再回车执行。
同一个 wrapper 也接管 `pomo -l <范围>,p`。脚本/管道里想拿 stdout，直接调用二进制：
`command pomo -c`。

### 计时行为

* 启动时**先写数据库**，再 `fork` 一个脱离终端的后台进程，所以可以关掉终端。
  番茄以目标时长开始；`-f` 开放式会话以 `mins = 0` 开始。会话结束后，`mins`
  一律是**实际经过的分钟数**。
* 番茄计到点后弹出**模态**通知，提供「完成 / 放弃」：macOS 用
  `osascript display dialog`，Linux 用 `notify-send --wait --action=...`（就是
  send-notify 那套），zenity 作为后备。两种选择都记录**从开始到点击弹窗的墙钟
  时间**（弹窗后等待的时间也算），四舍五入到整分钟；选「完成」记 `done = 1`，
  选「放弃」保留记录但 `done = 0`。
* `pomo -f` 开始一个**不预设时长的 flow**：没有目标、没有倒计时、不会弹窗。
  `pomo -k` 用同样的 `y`/`n` 选择结束它，并写入实际分钟。运行中的开放式会话用
  `mins = 0` 识别；结束后就是普通的完成/放弃记录。
* 全系统同一时刻只允许一个番茄或 flow。重复启动会打印正在运行那个的模式、已走过
  时长、tag、mark（同一个渲染函数也用于不带参数的 `pomo` 和 `-k`）。
* 会话运行中可以用 `pomo -t TAG` / `pomo -m MARK`（不带时长）更新这一行；
  弹窗会重新读取记录，所以新的 tag/mark 会出现在弹窗里。`-t ""` / `-m ""`
  可以清空对应字段。它们不能和 `-k` / `-l` / `-s` 一起使用。
* `pomo -k` 会先展示详情，再在终端询问：`y` 按实际分钟记为完成，`n` 保留记录但
  放弃（`done = 0`），回车、其他输入或 EOF（非交互/管道输入没有回答）都视为取消。
* 后台日志写在数据库旁边（`pomo.log`），排查弹窗问题时可看。

## 语言 / Language

默认英文，`--lang zh` 切中文，`POMO_LANG=zh` 可以把中文设成默认，`settings.lang` 是最后一道兜底
（`--lang` 优先级最高）：

```sh
pomo --lang zh -l        # 这一次用中文
export POMO_LANG=zh      # 之后都用中文（写进 ~/.my_zshrc 等 shell 配置）
export POMO_LANG=en      # 换回英文
sqlite3 "$(pomo --db-path)" "UPDATE settings SET value='zh' WHERE key='lang'"   # 永久（按数据库）
```

`POMO_LANG` 就是一个普通环境变量，没有配置文件：`pomo/i18n.py` 的 `detect_lang()` 依次读
`--lang`、环境变量、`settings.lang`（以只读方式打开，不会创建或修改数据库），后台计时进程由
父进程写入同名变量继承下去。优先级是 `--lang` > `POMO_LANG` > `settings.lang` > `en`。

所有文案集中在 `pomo/i18n.py` 的 `MESSAGES` 字典里（`en` / `zh` 两套，键完全对齐），
代码里不再出现写死的中文；后台计时进程会继承当前语言，所以弹窗和日志也是同一种语言。
新增语言只要往字典里加一份并加入 `LANGUAGES`。

## 数据

数据库**不属于仓库内容**（`.gitignore` 已忽略 `*.db`）。

* macOS：`~/Library/Application Support/pomo/pomo.db`
* Linux：`$XDG_DATA_HOME/pomo/pomo.db`（通常是 `~/.local/share/pomo/pomo.db`）
* 覆盖路径：`POMO_DB=/some/where/pomo.db pomo 25`

表结构：

```sql
-- 每一次会话（开始计时前就写入）
CREATE TABLE pomos (
  id        TEXT PRIMARY KEY,   -- uuid，便于点查点删
  at        TEXT NOT NULL,      -- 开始时间
  mins      REAL NOT NULL,      -- 会话结束后是整分钟的实际时长；运行中番茄为目标时长
  tag       TEXT,
  mark      TEXT,
  done      INTEGER NOT NULL DEFAULT 0,   -- 1 表示计入统计；放弃时为 0
  days_done INTEGER NOT NULL DEFAULT 0    -- 已并入 days 表后置 1
);

-- 每天的作息统计：0-24 每个自然小时区间内的分钟数
CREATE TABLE days (
  day     TEXT NOT NULL,   -- YYYY-MM-DD（本地时间）
  hour    INTEGER NOT NULL,
  minutes REAL NOT NULL DEFAULT 0,
  PRIMARY KEY (day, hour)
);

-- 状态切换记录
CREATE TABLE states (
  at    TEXT PRIMARY KEY,
  state TEXT NOT NULL      -- workday / weekend / holiday / vacation
);

-- 用户可调参数（打开数据库时自动补默认值；见上面的 settings 表）
CREATE TABLE settings (
  key   TEXT PRIMARY KEY,
  value TEXT NOT NULL
);

-- 运行态，只放当前运行的 id / pid
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
```

### `days` 表怎么长出来的

`days` 是给直方图用的**派生缓存**，不是事实来源。只有 `pomo -l` 会更新它；不带参数的
`pomo`（最近几天视图）直接读 `pomos`，所以会话一结束就能看到，而一个刚创建、或从来没跑过
`-l` 的数据库里，`days` 是空表或落后的，这都是正常的。

每次 `pomo -l` 会把所有 `done = 1` 且 `days_done = 0` 的记录并入 `days`：时长
**按自然小时线性切分**（跨小时、跨午夜都会拆到相邻桶里），然后把该行标记为
`days_done = 1`。逐行标记保证同一条记录只被统计一次。

这个标记对“完成顺序和开始顺序不一致”的会话很重要，例如更早开始、很晚才停止的
`-f` 开放式会话。旧数据库会自动迁移：原来的游标会转换成这个标记，并删除已废弃的
`flow` 列。

放弃的番茄或 flow 会把实际分钟保留在 `mins` 里，方便最近几天视图显示；但
`done = 0` 让它不进入汇总，也不进入 `days`（`days_done` 保持 0）。

### 直接查看 / 修改数据库

```sh
# 数据库路径（macOS 默认 ~/Library/Application Support/pomo/pomo.db）
pomo --db-path

# 进入交互式 shell
sqlite3 "$(pomo --db-path)"

# 一次性查询
sqlite3 -header -column "$(pomo --db-path)" "SELECT * FROM pomos ORDER BY at DESC LIMIT 10;"
```

常用：`.tables`、`.schema pomos`、`.headers on`、`.mode column`、`.quit`。

可调参数是 `settings` 表里的行：`SELECT key, value FROM settings` 就能看全
（见 [settings 表里的可调参数](#settings-表里的可调参数)）。
`meta` 只在有会话运行时存放运行态。

删记录（改前先备份：`cp "$(pomo --db-path)" ~/pomo-backup.db`）：

```sql
-- 删某一条（id 从 pomos 表里查）
DELETE FROM pomos WHERE id = '550e8400-e29b-41d4-a716-446655440000';

-- 删掉所有未计入的（done = 0；含正在运行的那条，建议先 pomo -k）
DELETE FROM pomos WHERE done = 0;
```

注意：`days` 是增量汇总出来的历史数据，直接删 `pomos` 不会自动扣减。改完之后可以整表重建：

```sql
DELETE FROM days;
UPDATE pomos SET days_done = 0 WHERE done = 1;
```

下次 `pomo -l` 会把所有已完成记录重新切分回 `days`。`states` 表手动删改时
注意保持时间顺序（`at` 是主键）。

### 统计口径

* 只统计 `done = 1` 的记录，且每条结束的会话都按**实际整分钟数**计入（包含弹窗
  等待时间）。用 `pomo -k` 或弹窗「放弃」的会话保持 `done = 0`，不计入汇总，也不
  进入 `days`。
* 裸 `pomo` 用 `✓` 表示计入、`…` 表示正在运行、`×` 表示已结束但未计入（放弃或未正常结束）。
* `-l` 默认不展示未计入的会话；带上 `f`（如 `pomo -l 2,s,f`）才会在汇总之后单独列出
  这些 `done = 0` 的记录，包括正在运行的 flow 和没有正常结束的 flow。它们不会计入
  tag/state 汇总和 `days`。
* 状态初始值为 `vacation`（`settings.initial_state`）；有 pomo 或 flow 运行时不能执行 `-s`。把状态切换成当前已经生效的
  那个状态时属于无操作，不会往 `states` 表里写一条无意义的记录。
* `-l` 的聚合维度默认是 tag，带 `s` 参数时改为 state（按记录开始时刻所处的状态归档）。
  完成的 flow 和普通番茄一样参与统计；它只是没有固定目标时长。
* 范围 ≥ `histogram_min_days`（默认 2 周）时额外打印 `days` 直方图：默认按小时段汇总，带 `s` 时按「小时段 × state」分层。

## 从源码开发

```sh
git clone git@github.com:qqiwei/cli-toolkit.git
cd cli-toolkit/packages/pomo

# 可编辑安装（改代码立即生效，补全也能用）
pipx install --include-deps --editable .
# 或者用普通 venv： python3 -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"

python3 -m unittest discover -s tests -v
```

不安装也可以直接跑：`./bin/pomo 25` 会把仓库根目录加进 `PYTHONPATH`，只是没有 shell 补全。

代码结构：

```
pomo/
  cli.py       参数解析与各子命令流程
  completion.py shell 补全（argcomplete）
  i18n.py      en/zh 文案字典（代码里唯一的中文来源）
  duration.py  时长解析（25 / 90m / 1.5h / 1h30m）
  session.py   单实例检查、后台启停、flow 结束、运行中信息渲染
  timer.py     后台进程（_run）：番茄到点弹窗，flow 等待停止
  notify.py    跨平台阻塞式通知
  stats.py     lookup 统计、days 增量与状态机
  config.py    settings 可调参数：默认值、取值范围与类型化读取
  command.py   pomo -c：最近会话的 fzf 选择器与命令组装
  db.py        sqlite 结构、路径、运行态元信息与配置默认值落库
```

版本号写在 `pyproject.toml`（`version = "0.2.1"`）；运行时 `pomo/__init__.py` 通过
`importlib.metadata.version("pomo-timer")` 读取安装出来的版本，源码直跑时回退到同一个字面量。

## 发布（维护者）

PyPI 发行名是 `pomo-timer`，命令名是 `pomo`。发布分两步：先本地构建并检查，
再推一个 `pomo-v*` tag 让 GitHub Actions 用 trusted publishing 上传。

```sh
# 0. 改版本号（pyproject.toml 与 pomo/__init__.py 的回退值）
# 1. 构建
python3 -m pip install build twine
rm -rf dist/
python3 -m build
python3 -m twine check dist/*

# 2. 先发 TestPyPI 验证（可选，但推荐）
python3 -m twine upload --repository testpypi dist/*
pipx install --index-url https://test.pypi.org/simple/ pomo-timer

# 3. 打 tag 并推送，workflow 会跑测试 -> 构建 -> twine check -> 上传 PyPI
git tag pomo-v0.2.1
git push origin main --tags
```

`.github/workflows/publish.yml` 的行为：

* `main` 分支和 PR：在 Python 3.11 / 3.13 / 3.14 上跑单元测试、构建、`twine check`、
  在干净 venv 里装 wheel 做一次 smoke test；
* 推 `pomo-v*` tag：额外执行 `pypa/gh-action-pypi-publish`（OIDC trusted publishing，
  不需要把 token 放进 secrets）。首次发布前在 PyPI 的 *Publishing* 页面把
  `qqiwei/cli-toolkit`、workflow `publish.yml` 与 environment `pypi` 绑定即可。

手工发布（没有 CI 时）就是最后一行换成 `python3 -m twine upload dist/*`，
认证用 `~/.pypirc` 或 `TWINE_USERNAME=__token__ TWINE_PASSWORD=pypi-...`。

