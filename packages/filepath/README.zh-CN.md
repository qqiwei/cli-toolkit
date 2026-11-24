# filepath

[English](README.md) | **简体中文**

一个 shell 函数，封装 [`fzf`](https://github.com/junegunn/fzf) 来模糊选择文件路径。
交互式筛选，按 **Enter** 打印并复制到剪贴板；按 **Ctrl+A** 一键选中**所有**匹配项。

```
$ filepath
src/main.py
src/utils.py
# 选中的路径会同时打印到终端和复制到剪贴板

$ fp -d ~/codes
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
git clone git@github.com:qqiwei/cli-toolkit.git ~/codes/github/cli-toolkit
echo '. ~/codes/github/cli-toolkit/packages/filepath/filepath.sh' >> ~/.zshrc
exec zsh
```

bash 用户把同一行追加到 `~/.bashrc`，再开一个新终端。

脚本会自动定义 `fp` 别名。你也可以自己加：

```sh
echo 'alias fp=filepath' >> ~/.zshrc
```

## 用法

```
filepath [--dir DIR] [--path] [--space MODE] [--help]
         [-d DIR]    [-p]       [-s MODE]     [-h]

  -d, --dir DIR     搜索起始目录（默认：当前目录）
  -p, --path        输出绝对路径（默认：相对于 DIR 的路径）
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
| Tab     | 多选模式下切换选中                    |
| Ctrl+A  | 全选所有匹配项并确认                  |
| Ctrl+E  | 确认选择，逐条复制到剪贴板            |

示例：

```sh
# 在当前目录搜索，交互式选择文件。
filepath

# 使用别名。
fp

# 搜索其他目录。
fp -d ~/codes/github/cli-toolkit

# 输出绝对路径。
fp -p

# NUL 分隔输出，配合 xargs -0 安全处理文件名中的空格。
fp -s null | xargs -0 echo

# 转义空格（每个空格变成 "\ "）。
fp -s escape
```

## 环境变量

| 变量             | 默认值                                                          | 说明                         |
| ---------------- | --------------------------------------------------------------- | ---------------------------- |
| `FP_EXCLUDE`     | `.git node_modules .venv venv __pycache__ dist build .DS_Store` | 空格分隔的排除模式           |
| `NO_COLOR`       | 未设置                                                          | 设置后 `--help` 不显示颜色   |
| `CLICOLOR_FORCE` | `0`                                                             | 设为 `1` 时强制彩色 `--help` |

## 实现方式

shell 函数用 `find` 构建文件列表，prune 掉常见垃圾目录。列表通过管道传给
`fzf`，以多选模式运行，并自定义 Ctrl+A 绑定（`select-all+accept`）。fzf 返回
的结果同时打印到 stdout 和复制到剪贴板（通过 `pbcopy` 或 `xclip`/`xsel`）。

## 开发

```sh
bash tests/test_filepath.sh
zsh  tests/test_filepath.sh
```

测试覆盖参数解析、帮助/版本输出、排除逻辑和剪贴板命令检测。fzf 本身是交互式的，
测试不调用它，只覆盖非交互逻辑。

## 许可证

MIT，见 [LICENSE](LICENSE)。
