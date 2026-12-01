# clipboard

[English](README.md) | **简体中文**

一个基于 fzf 的命令行剪贴板历史。内容保存在纯文本 JSON Lines 文件里，每次运行
捕获当前剪贴板，再用 fzf 选择历史条目复制回去。

```sh
clipboard            # 捕获当前剪贴板，选择历史并复制
clipboard hello      # 添加 hello 并复制
clipboard -l         # 按最新在前列出历史
```

通常把它别名为 `cb`：

```sh
alias cb=clipboard
```

## 用途

系统剪贴板管理器通常是图形界面的。`clipboard` 在终端里提供类似的体验：每次运行
先捕获当前剪贴板，fzf 展示历史，回车把选中的条目复制回剪贴板。多行文本会原样
保留。

## 依赖

- Python 3.11+
- `fzf`：模糊选择器（可选；没有时退回编号列表）
- 剪贴板工具：
  - macOS：`pbcopy` / `pbpaste`（系统自带）
  - Linux：`wl-copy` / `wl-paste`（Wayland），或 `xclip` / `xsel`（X11）
  - Windows：`clip` / PowerShell `Get-Clipboard`
- `readline`：可选，只在没有 fzf 时用于单行编辑

没有剪贴板写入工具时，选中的内容会直接打印；没有读取工具时，`-c` 和默认选择器
里的自动捕获会跳过。

## 安装

从源码安装：

```sh
git clone git@github.com:qqiwei/cli-toolkit.git
cd cli-toolkit/packages/clipboard
pipx install --editable .      # 命令名是 clipboard
# 也可以不安装直接运行：
./clipboard --version
```

## 用法

```sh
clipboard                      # 捕获剪贴板，选择并复制
clipboard TEXT...              # 添加文本并复制
clipboard -c                   # 只把当前剪贴板加入历史一次
clipboard -c on                # 打开后台监听
clipboard -c off               # 关闭后台监听
clipboard -c state             # 查看监听是否在运行
clipboard -l                   # 列出历史，最新的在前
clipboard -l PATTERN           # 只列出包含 PATTERN 的条目
clipboard -d                   # 连续删除，Esc 退出
clipboard -d PATTERN           # 删除所有包含 PATTERN 的条目
clipboard -e                   # 连续编辑，Esc 退出
clipboard -e OLD NEW           # 把所有条目里的 OLD 替换为 NEW
clipboard -p                   # 显示历史文件路径
clipboard -p PATH              # 把历史复制到 PATH，以后使用新路径
clipboard -L                   # 显示限制（默认 200 条）
clipboard -L 50                # 最多保留 50 条
clipboard -L 50,198            # 同时丢弃单行超过 198 字符的条目
clipboard -L c198,r50          # 同上，用字母写清楚（c=列，r=行）
clipboard -v                   # 显示版本
clipboard -h                   # 帮助和依赖检查
```

多个参数会用单个空格拼起来。参数里的换行仍属于同一个条目，不会拆成多条。

说明：

- 默认选择器会先捕获当前剪贴板；如果剪贴板为空，就只展示现有历史。
- `clipboard -c` 只捕获一次。`clipboard -c on` 会启动一个脱离终端的后台监听，
  默认每 0.5 秒读取一次剪贴板，把每个新值作为一条记录加入历史；`clipboard -c
  off` 停止监听；`clipboard -c state` 查看是否在运行以及 pid。监听进程在 shell
  退出后仍会继续，但不会随登录自动启动——需要时手动运行 `clipboard -c on`。
  pid 保存在默认历史文件旁边的 `watch.pid`。
- 历史默认最多保留 200 条；新条目加入时，超出上限的最旧条目会被丢弃。
  `clipboard -L LIMIT` 会修改限制，行数变小时立即裁剪当前历史，并记住这个配置；
  `clipboard -L` 按 `ROWS` 或 `ROWS,COLS` 打印当前限制。
- `LIMIT` 可以只写数字：第一个是行数、第二个是单行最大字符数（`200` 或
  `200,198`）；也可以带字母：`r` 表示行数、`c` 表示列数（单行最大字符数），
  顺序随意（`c198,r200`）。没写的那个限制保持原值。两个值都必须是正整数。
- 列限制只对之后写入的条目生效：新条目只要有一行超过该长度，就完全不记录
  （不做截断）。捕获和选择时会向 stderr 说明；后台 watcher 会静默跳过。已有
  历史不会再检查或缩短。只是复制、不要求记录的场景（例如 `clipboard TEXT`）
  仍然照常复制。
- 条目会去重；再次添加或捕获已存在的条目会把它移到最新位置。
- `-l` 每行输出一个转义后的条目，所以多行内容显示为 `line1\nline2`。fzf 看到和
  搜索的也是这个表示。
- `-d PATTERN` 和 `-e OLD NEW` 都按字面子串匹配。
- 选择时按 `Tab` 会选中当前条目并下移一行；再按 Enter 会把所有选中的条目用
  换行拼接后复制。按两次 Ctrl-D 删除所有选中的条目（没有选中时只删当前项）；
  按两次 Ctrl-E 编辑当前聚焦条目。第一次按下会显示 `delete?> ` / `edit?> ` 和
  `delete> <文本>` / `edit> <文本>` 标题；第二次才执行。操作后选择器会重新打开，
  保留当前搜索词，并让光标回到原来的位置：删除后停在补上来的那一行，编辑后停在
  改好的条目上。
- Ctrl-V 会切换当前搜索词的“反向匹配”：每个词前面加上 fzf 的 `!` 前缀，
  包含这些词的行会被隐藏（类似 `grep -v`）。再按一次 Ctrl-V 恢复正常搜索。
  `-d` / `-e` 的选择器里也可以用同一个键。
- 单行条目在 fzf 输入框里编辑；多行条目会用 `VISUAL` / `EDITOR` 打开临时文件。
- `clipboard -p PATH` 的时间戳规则和 `mark` 一致：目标更新时拒绝覆盖，目标更早
  时询问 `[y/N]`。
- Esc / Ctrl-C 退出码 130；历史为空时退出码 1。

## 存储

每条记录是一个 JSON 字符串，一行一条，UTF-8，最新的在最后。文件权限 `0600`，
放在仓库之外：

| 平台 | 默认路径 |
| --- | --- |
| macOS | `~/Library/Application Support/clipboard/history.jsonl` |
| Linux / 其他 | `$XDG_DATA_HOME/clipboard/history.jsonl`（通常是 `~/.local/share/clipboard/history.jsonl`） |

执行 `clipboard -p PATH` 后，路径会保存到默认 `history.jsonl` 旁边的 `path`
文件；`clipboard -L LIMIT` 设置的行/列限制保存在同目录的 `limit` 文件
（一行：`ROWS` 或 `ROWS COLS`）。
`CLIPBOARD_FILE` 的优先级高于保存的路径。

### 环境变量

| 变量 | 作用 |
| --- | --- |
| `CLIPBOARD_FILE` | 换一个历史文件（支持 `~`） |
| `CLIPBOARD_FZF` | 指定别的选择器，代替 `fzf` |
| `CLIPBOARD_PROMPT` | 选择器提示符（默认 `clipboard> `） |
| `CLIPBOARD_COPY` | 写剪贴板的命令 |
| `CLIPBOARD_PASTE` | 读剪贴板的命令 |
| `CLIPBOARD_POLL` | 后台监听轮询间隔（秒，默认 `0.5`） |
| `VISUAL` / `EDITOR` | 多行条目的编辑器 |

## 开发

```sh
cd packages/clipboard
PYTHONPATH=. python3 -m unittest discover -s tests -v
```

测试使用假的剪贴板和 fzf 命令，不会碰真实剪贴板或历史。fzf 选择器放在
`picker.py`，是 `packages/common/picker.py` 的副本；修改共享文件后，在仓库根
目录运行 `make sync-picker` 同步。

## 发布

版本号写在 `pyproject.toml`（`clipboard_cli/__init__.py` 里有回退值）。推一个
`clipboard-v*` tag，workflow 会跑测试、构建 sdist/wheel、检查元数据，并通过
PyPI trusted publishing 发布（不需要 API token）：

```sh
git tag clipboard-v0.1.0
git push origin main --tags
```

首次发布前，在 PyPI 添加 pending publisher：项目 `clipboard-stash`，owner
`qqiwei`，仓库 `cli-toolkit`，workflow `publish.yml`，环境 `pypi`。

## 许可证

MIT，见 [LICENSE](LICENSE)。
