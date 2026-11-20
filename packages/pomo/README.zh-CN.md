# pomo

[English](README.md) | **简体中文**

一个命令行**番茄钟**：固定时长番茄、后台计时、桌面弹窗提醒（必须点击才消失）、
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
pomo                     # 看正在跑的番茄/flow + 今日记录
pomo -l                  # 最近一周按 tag 的汇总
pomo -l 2,s,f            # 两周、按 state、附带未完成任务
```

升级 / 卸载（**数据不会被删**）：

```sh
pipx upgrade pomo-timer
pipx uninstall pomo-timer
```

## 配置（用户）

没有配置文件，只有三个环境变量（写进 `~/.zshrc` / `~/.bashrc` 之类的 shell 配置里）：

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
| `pomo` | 显示正在运行的 pomo 或 flow（目标时长 / 已经走过 / tag / mark）＋ 今日记录 |
| `pomo 25` | 开始 25 分钟的番茄，默认单位是分钟 |
| `pomo 90m` / `pomo 1.5h` / `pomo 1h30m` | 时长可带单位 `h`、`m`（直接跟在数字后面） |
| `pomo 25 -t study -m "读第 3 章"` | 附加 tag 与 mark |
| `pomo -f` / `pomo --flow` | 开始一个不预设时长的 flow；用 `pomo -k` 结束 |
| `pomo -k` | 先打印运行详情再询问。番茄用 `[y/N]`；flow 提供 `y=完成`、`s=跳过`、`N=取消`。完成的 flow 写入实际分钟（`done = 1`）；跳过的 flow 和中止的番茄保持 `done = 0`，不计入统计和 `days` |
| `pomo -l` | 最近一周汇总，默认按 tag 聚类 |
| `pomo -l 2w` / `pomo -l 1m` | 最近 2 周 / 最近 1 个月（`m` = month，`w` = week） |
| `pomo -l 2,s` | 时间段 ≥ 2 周时输出 `days` 小时段直方图，并按 state 归类汇总 |
| `pomo -l 2,s,f` | 额外列出未完成（`done = 0`）的任务；不加 `f` 时默认不展示 |
| `pomo -s workday` | 切换状态：`workday` / `weekend` / `holiday` / `vacation` |
| `pomo -s` | 查看当前状态和最近的状态切换 |
| `pomo --db-path` | 打印 sqlite 数据库路径（配合 `sqlite3 "$(pomo --db-path)"`） |
| `pomo --lang zh` | 切换中文界面（默认英文 `en`，也可用 `POMO_LANG=zh`） |

### 计时行为

* 启动时**先写数据库**，再 `fork` 一个脱离终端的后台进程，所以可以关掉终端。
  番茄会写入目标时长；flow 则以 `mins = 0`、`flow = 1` 开始。
* 番茄计到点后弹出**模态**通知：macOS 用 `osascript display dialog`，Linux 用
  `notify-send --wait --action=...`（就是 send-notify 那套），都要求点击「好的」。
  点击后该行 `done` 置为 `1`。
* `pomo -f` 开始一个**不预设时长的 flow**：没有目标、没有倒计时、不会弹窗。
  `pomo -k` 会给出三个选择：`y` 完成（写入实际分钟，`done = 1`）；`s` 跳过
  （保留实际分钟用于记录，但 `done = 0`，不计入统计）；`N` 取消并继续运行。
* 全系统同一时刻只允许一个番茄或 flow。重复启动会打印正在运行那个的模式、已走过
  时长、tag、mark（同一个渲染函数也用于不带参数的 `pomo` 和 `-k`）。
* `pomo -k` 会先展示详情，再在终端询问。番茄用 `[y/N]`：y 中止（`done = 0`），
  N 继续运行。flow 用 `y` 完成、`s` 跳过（`done = 0`）、`N` 取消。回车、其他输入
  或 EOF（非交互/管道输入没有回答）都视为取消。
* 后台日志写在数据库旁边（`pomo.log`），排查弹窗问题时可看。

## 语言 / Language

默认英文，`--lang zh` 切中文，`POMO_LANG=zh` 可以把中文设成默认（`--lang` 优先级更高）：

```sh
pomo --lang zh -l        # 这一次用中文
export POMO_LANG=zh      # 之后都用中文（写进 ~/.my_zshrc 等 shell 配置）
export POMO_LANG=en      # 换回英文
```

`POMO_LANG` 就是一个普通环境变量，没有配置文件：`pomo/i18n.py` 的 `detect_lang()` 读它，
后台计时进程由父进程写入同名变量继承下去；`--lang` 优先于它。优先级大致是
`--lang` > `POMO_LANG` > `en`。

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
  mins      REAL NOT NULL,      -- 番茄的目标时长；flow 结束（完成或跳过）后是实际分钟数
  tag       TEXT,
  mark      TEXT,
  done      INTEGER NOT NULL DEFAULT 0,   -- 弹窗被点击或完成 flow 后置 1
  flow      INTEGER NOT NULL DEFAULT 0,   -- 1 表示不预设时长的 flow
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

-- 元信息（当前运行的 id / pid 等）
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
```

### `days` 表怎么长出来的

每次 `pomo -l` 会把所有 `done = 1` 且 `days_done = 0` 的记录并入 `days`：时长
**按自然小时线性切分**（跨小时、跨午夜都会拆到相邻桶里），然后把该行标记为
`days_done = 1`。逐行标记保证同一条记录只被统计一次。

这个标记对 flow 很重要：flow 可能比其他记录更早开始、却很晚才结束，完成顺序和开始
顺序不一致。旧数据库会自动迁移，原来的游标会转换成这个标记。

跳过的 flow 会把实际分钟保留在 `mins` 里，方便今日/未完成视图显示；但 `done = 0`
让它不进入汇总，也不进入 `days`（`days_done` 保持 0）。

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

删记录（改前先备份：`cp "$(pomo --db-path)" ~/pomo-backup.db`）：

```sql
-- 删某一条（id 从 pomos 表里查）
DELETE FROM pomos WHERE id = '07ae5830-e0fa-47fd-a57d-917c18bc5c10';

-- 删掉所有未完成的（含正在运行的那条，建议先 pomo -k）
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

* 只统计 `done = 1` 的记录。完成的 flow 按**实际分钟数**计入；跳过的 flow 和 `-k`
  中止的番茄保持 `done = 0`，不计入汇总，也不进入 `days`。
* `-l` 默认不展示未完成的会话；带上 `f`（如 `pomo -l 2,s,f`）才会在汇总之后单独列出
  这些 `done = 0` 的记录，包括正在运行的 flow 和没有正常结束的 flow。它们不会计入
  tag/state 汇总和 `days`。
* 状态初始值为 `vacation`；有 pomo 或 flow 运行时不能执行 `-s`。把状态切换成当前已经生效的
  那个状态时属于无操作，不会往 `states` 表里写一条无意义的记录。
* `-l` 的聚合维度默认是 tag，带 `s` 参数时改为 state（按记录开始时刻所处的状态归档）。
  结束的 flow 和普通番茄一样参与统计；它没有固定目标时长。
* 范围 ≥ 2 周时额外打印 `days` 直方图：默认按小时段汇总，带 `s` 时按「小时段 × state」分层。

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
  db.py        sqlite 结构、路径与元信息
```

版本号写在 `pyproject.toml`（`version = "0.2.0"`）；运行时 `pomo/__init__.py` 通过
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
git tag pomo-v0.2.0
git push origin main --tags
```

`.github/workflows/publish-pomo.yml` 的行为：

* `main` 分支和 PR：在 Python 3.11 / 3.13 / 3.14 上跑单元测试、构建、`twine check`、
  在干净 venv 里装 wheel 做一次 smoke test；
* 推 `pomo-v*` tag：额外执行 `pypa/gh-action-pypi-publish`（OIDC trusted publishing，
  不需要把 token 放进 secrets）。首次发布前在 PyPI 的 *Publishing* 页面把
  `qqiwei/cli-toolkit`、workflow `publish-pomo.yml` 与 environment `pypi` 绑定即可。

手工发布（没有 CI 时）就是最后一行换成 `python3 -m twine upload dist/*`，
认证用 `~/.pypirc` 或 `TWINE_USERNAME=__token__ TWINE_PASSWORD=pypi-...`。

