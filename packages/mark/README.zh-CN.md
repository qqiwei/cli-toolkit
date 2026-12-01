# mark

[English](README.md) | **简体中文**

一个极简的命令行「随手记」清单：用 `mark <文本>` 记下一行，之后直接敲
`mark`，像 fzf 一样模糊匹配，选中就复制到剪贴板。没有数据库、没有依赖——
就是一个纯文本文件加 [`fzf`](https://github.com/junegunn/fzf)。

```
$ mark https://example.com/read-later
$ mark 问一下 Alice 发票的事
$ mark
  > 问一下 Alice 发票的事            # 打开 fzf，输入几个字
问一下 Alice 发票的事                # 回车：已复制到剪贴板
```

## 用途

有时候只是想临时放一个链接、地址、单号或一句话。`mark` 把它存成一行，
下次敲 `mark` 模糊找出来、回车即复制，可以直接粘贴到任何地方。

## 依赖

- Python 3.11+
- `fzf`（可选；没有时退化为编号选择）
- 剪贴板工具：macOS 用 `pbcopy`，Linux 用 `wl-copy` / `xclip` / `xsel`，
  Windows 用 `clip`。一个都找不到时只把选中的内容打印出来。

## 安装

PyPI 发行名是 `mark-stash`，命令名仍然是 `mark`：

```sh
pipx install mark-stash          # 推荐：独立环境
uv tool install mark-stash
pip install --user mark-stash
```

升级 / 卸载（记录不会丢）：

```sh
pipx upgrade mark-stash
pipx uninstall mark-stash
```

从源码安装：

```sh
git clone git@github.com:qqiwei/cli-toolkit.git
cd cli-toolkit/packages/mark
pipx install --editable .      # 改代码立即生效，命令仍是 mark
# 或者不安装，直接跑：
./mark --version
```

## 用法

```sh
mark 买牛奶、鸡蛋                  # 记录一行
mark "https://example.com"       # 有空格或 shell 特殊字符时加引号
mark                             # 模糊匹配并复制；Ctrl-D/Ctrl-E 按两次删除/编辑；Ctrl-V 反向筛选
mark -l                          # 列出所有记录，最新的在前
mark -l PATTERN                  # 只列出包含 PATTERN 的记录
mark -d                          # 连续删除，Esc 退出
mark -d PATTERN                  # 删除所有包含 PATTERN 的行
mark -e                          # 连续编辑，Esc 退出
mark -e OLD NEW                  # 把所有行里的 OLD 替换为 NEW
mark -p                          # 显示记录文件的位置
mark -p PATH                     # 把记录复制到 PATH，以后使用新路径
mark -v                          # 显示版本
mark -h                          # 帮助和依赖检查
mark -- -l                       # 记录以短横线开头的内容
```

说明：

- 多个参数会用单个空格拼起来：`mark 买牛奶 鸡蛋` 记录的是 `买牛奶 鸡蛋`。
- 一个参数里的换行会拆成多条记录：`mark "$(pbpaste)"` 会把剪贴板里每一行
  分别记下来。
- 记录已存在的行时，会把它移到最新位置，而不是产生重复。
- `mark -l PATTERN` 按字面子串筛选列表，仍然最新的在前。没有匹配时输出为空、
  退出码 0；空的 PATTERN 会被拒绝。
- `mark -d` 每删掉一条会继续等待下一条，并保留当前的 fzf 搜索词和光标位置，
  可以连续删除多条；按 Esc 才退出。列表删空时会自动退出。
- `mark -d PATTERN` 不打开选择器，直接删除所有包含 `PATTERN` 的行（按字面量
  子串匹配）。空的 PATTERN 会被拒绝。
- `mark -e` 用同样的方式选中一条，然后重新打开 fzf，把原文预填在输入框里，
  直接改完回车保存，按 Esc 取消。保存后选择器会带着当前搜索词重新打开，并把
  光标放回刚改好的那条，可以连续编辑多条；按 Esc 停止。改成已存在的文本会去掉
  旧的重复行；改成空内容会被拒绝，清单保持不变。
- `mark -e OLD NEW` 不打开选择器，直接把所有行里每一处字面量 `OLD` 替换成
  `NEW`。如果替换后产生重复，保留较新的那条；如果 `NEW` 为空，替换后变成空行
  的记录会被删除。空的 `OLD` 会被拒绝。
- `mark -p PATH` 会把当前记录文件复制到 `PATH`，并记住新的位置。如果 `PATH`
  已存在：目标文件更新时拒绝覆盖；目标文件更早时询问 `[y/N]` 再决定。当前
  记录文件还不存在时不会复制：目标不存在就创建一个空文件，目标已存在则直接
  改用目标文件。`MARK_FILE` 仍然优先于保存的路径，所以使用 `-p PATH` 前需要
  先取消该环境变量。
- `mark -h` 在普通帮助之后，会检查本机的 Python、`fzf`、剪贴板工具和
  `readline`；`fzf` 那一行还会说明没有 fzf 时 `readline` 是否可用。
- 直接运行 `mark` 选择时，可以按两次 Ctrl-D 删除选中的记录，或按两次 Ctrl-E
  编辑它。第一次按下会把提示符变成 `delete?> ` / `edit?> `，并在标题栏显示
  `delete> <文本>` / `edit> <文本>`；在同一个条目上再按一次才会执行操作。
  操作后选择器会重新打开，可以继续浏览或连续删除多条；Esc / Ctrl-C 仍然是取消。
  没有用 Ctrl-M 作为编辑键，因为终端里它就是回车键。
- Ctrl-V 会切换当前搜索词的“反向匹配”：每个词前面加上 fzf 的 `!` 前缀，
  包含这些词的行会被隐藏（类似 `grep -v`）。再按一次 Ctrl-V 恢复正常搜索。
  `-d` / `-e` 的选择器里也可以用同一个键。
- 取消选择（Esc / Ctrl-C）时退出码是 130。
- 列表为空时直接运行 `mark` 会提示先记录，退出码 1。

## 存储

纯文本，一行一条，UTF-8，最新的在最后一行。文件权限是 `0600`，且放在仓库
之外：

| 平台 | 默认路径 |
| --- | --- |
| macOS | `~/Library/Application Support/mark/marks.txt` |
| Linux / 其他 | `$XDG_DATA_HOME/mark/marks.txt`（通常是 `~/.local/share/mark/marks.txt`） |

执行 `mark -p PATH` 后，选中的路径会保存到默认 `marks.txt` 旁边的 `path`
文件里（例如 `~/Library/Application Support/mark/path`）。删除这个 `path`
文件即可回到默认位置。`MARK_FILE` 的优先级高于保存的路径。

因为是纯文本，你可以直接编辑、用 `grep` 搜，或者跟笔记一起同步。仓库的
`.gitignore` 忽略了 `*.txt`，所以它不会被误提交。

### 环境变量

| 变量 | 作用 |
| --- | --- |
| `MARK_FILE` | 换一个记录文件（支持 `~`） |
| `MARK_FZF` | 指定别的选择器，代替 `fzf` |
| `MARK_PROMPT` | 选择器的提示符（默认 `mark> `） |

## 开发

```sh
git clone git@github.com:qqiwei/cli-toolkit.git
cd cli-toolkit/packages/mark
pipx install --editable .
python3 -m unittest discover -s tests -v
```

目录结构：

```
mark_cli/
  __init__.py   版本号读取
  __main__.py   python -m mark_cli
  cli.py        存储、选择器、剪贴板与 argparse 入口
  picker.py     共用的 fzf 选择器（Tab 多选、Ctrl-D / Ctrl-E 助手、Ctrl-V 反向筛选）
mark            源码启动器（把仓库根目录加进 sys.path）
```

测试会把 `MARK_FILE` 指向临时文件，不会动你的真实清单。`picker.py` 是
`packages/common/picker.py` 的副本；修改共享文件后，在仓库根目录运行
`make sync-picker` 同步。

## 卸载

```sh
pipx uninstall mark-stash
```

想连记录一起删掉：

```sh
rm -r ~/Library/Application\ Support/mark    # macOS
rm -r ~/.local/share/mark                    # Linux
```

## 发布（维护者）

版本号写在 `pyproject.toml`（`mark_cli/__init__.py` 里有同样的回退值）。推一个
`mark-v*` tag，workflow 会跑测试、构建、`twine check`，然后用 PyPI trusted
publishing 上传（不需要 API token）：

```sh
git tag mark-v0.2.0
git push origin main --tags
```

首次发布前在 PyPI 添加 pending publisher：项目 `mark-stash`、owner `qqiwei`、
仓库 `cli-toolkit`、workflow `publish.yml`、environment `pypi`。

## 许可证

MIT，见 [LICENSE](LICENSE)。
