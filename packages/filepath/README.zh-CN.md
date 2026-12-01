# filepath

[English](README.md) | **简体中文**

一个 shell 函数，封装 [`fzf`](https://github.com/junegunn/fzf) 来模糊选择文件路径。
交互式筛选，按 **Enter** 打印并复制到剪贴板；按 **Ctrl+A** 一键选中**所有**匹配项。

```
$ filepath
src/main.py
src/utils.py
# 选中的路径会同时打印到终端和复制到剪贴板

$ fp -d ~/src
# 别名 fp，搜索其他目录
```

## 用途

`fzf` 很好用，但"找个文件、复制它的路径"这个常见流程总要额外几步。`filepath`
封装了 fzf，提供合理的默认值：自动排除垃圾目录、原生支持多选、**Ctrl+A** 一键
全选——结果同时打印到 stdout **并**通过 `pbcopy`（macOS）或 `xclip`/`xsel`
（Linux）复制到剪贴板。

## 依赖

- bash 或 zsh
- [fzf](https://github.com/junegunn/fzf)
- `pbcopy`（macOS 自带）或 `xclip`/`xsel`（Linux）

## 安装

克隆仓库，然后在 shell 配置里 source `filepath.sh`：

```sh
git clone git@github.com:qqiwei/cli-toolkit.git ~/src/cli-toolkit
echo '. ~/src/cli-toolkit/packages/filepath/filepath.sh' >> ~/.zshrc
exec zsh
```

bash 用户把同一行追加到 `~/.bashrc`，再开一个新终端。

脚本会自动定义 `fp` 别名。你也可以自己加：

```sh
echo 'alias fp=filepath' >> ~/.zshrc
```

## 用法

```
filepath [--dir DIR] [--realpath] [--folder[=MODE]] [--space MODE] [--help]
         [-d DIR]    [-r]        [-f [MODE]]         [-s MODE]     [-h]

  -d, --dir DIR     搜索起始目录（默认：当前目录）
  -r, --realpath    输出绝对路径（默认：相对于 DIR 的路径）
  -f, --folder      只列出目录，不列出普通文件
                    可选 MODE（用 --folder=MODE 或 -f MODE 传入）：
                       cd      – 直接 cd 到选中的目录
  -s, --space MODE  输出路径中空格的处理方式：
                       null    – 用 NUL (\0) 分隔路径（替代换行）
                       escape  – 每个空格前加反斜杠 (\)
                       default – 不做任何处理（默认）
  -h, --help        显示帮助
```

fzf 界面按键：

| 按键    | 动作                                 |
| ------- | ------------------------------------ |
| Enter   | 确认当前选择（打印 + 复制到剪贴板）   |
| Tab     | 选中当前项并下移一行（多选）          |
| Ctrl+A  | 全选所有匹配项并确认                  |
| Ctrl+E  | 全选所有匹配项并确认，逐条复制到剪贴板 |
| Ctrl+V  | 切换 VS Code 模式（header 显示 ON/OFF） |

VS Code 模式打开时，Enter / Ctrl+A / Ctrl+E 会用 VS Code 打开选中的文件
（绝对路径），不再复制到剪贴板。`FP_VSCODE=1` 可以让它默认就是开启状态。

`--folder=cd` 模式下 picker 的行为不同：Enter 会把当前 shell 的工作目录切换到
选中的目录并打印其绝对路径；不会复制到剪贴板、不会用 VS Code 打开，Ctrl+V 也
被禁用。如果通过 Tab / Ctrl+A 选中了多项，只取第一项（shell 只能处在一个目录
里）。另外，只有直接调用 `filepath` 时 cd 才会生效——放进 `$(...)` 或管道里
运行只会影响子 shell，父 shell 仍停在原目录。

示例：

```sh
# 在当前目录搜索，交互式选择文件。
filepath

# 使用别名。
fp

# 选文件后按 Ctrl+V 再按 Enter，用 VS Code 打开。
fp

# 默认开启 VS Code 模式，再用 Tab / Ctrl+A 选择。
FP_VSCODE=1 fp

# 搜索其他目录。
fp -d ~/src/cli-toolkit

# 输出绝对路径。
fp -r

# 只列出目录（不包含普通文件）。
fp -f

# 选择绝对目录路径，例如粘贴到其他命令里。
fp -f -r

# 选择目录并直接 cd 进去（直接调用，不要放在 $(...) 里）。
fp -f cd
fp --folder=cd

# NUL 分隔输出，配合 xargs -0 安全处理文件名中的空格。
fp -s null | xargs -0 echo

# 转义空格（每个空格变成 "\ "）。
fp -s escape
```

## 环境变量

| 变量             | 默认值                                                          | 说明                         |
| ---------------- | --------------------------------------------------------------- | ---------------------------- |
| `FP_EXCLUDE`     | `.git node_modules .venv venv __pycache__ dist build .DS_Store` | 空格分隔的排除模式           |
| `FP_CODE`        | `code`                                                          | Ctrl+V 打开文件使用的命令    |
| `FP_VSCODE`      | `0`                                                             | 设为 `1` 时默认开启 VS Code 模式 |
| `NO_COLOR`       | 未设置                                                          | 设置后 `--help` 不显示颜色   |
| `CLICOLOR_FORCE` | `0`                                                             | 设为 `1` 时强制彩色 `--help` |

## 实现方式

shell 函数用 `find` 构建文件列表，prune 掉常见垃圾目录。列表通过管道传给
`fzf`，以多选模式运行，并绑定三个按键：Ctrl+A 全选并确认；Ctrl+E 全选并在
临时目录留下标记，退出后逐条复制；Ctrl+V 翻转一个 VS Code 状态文件并刷新
header。fzf 返回的结果先打印到 stdout，然后按模式复制到剪贴板（`pbcopy` 或
`xclip`/`xsel`）或用 `code` 打开。`--folder=cd` 时则直接把选中的目录设为当前
shell 的工作目录（仅对直接调用该函数的那个 shell 生效）。

## 开发

```sh
bash tests/test_filepath.sh
zsh  tests/test_filepath.sh
```

测试覆盖参数解析、帮助/版本输出、排除逻辑、`find` → picker 流程（通过假的
`fzf`）、Ctrl+E 逐条复制以及 VS Code 模式。测试不会真正驱动 fzf 界面。

## 许可证

MIT，见 [LICENSE](LICENSE)。
