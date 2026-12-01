# highlight

[English](README.md) | **简体中文**

一个很小的 shell 函数：把管道输出里的多个关键词用暗色系配色高亮出来。灵感来自
[hhighlighter](https://github.com/paoloantinori/hhighlighter)，但**不依赖 `ack`**——
由一个短小的 Perl 程序逐行扫描，并把每个匹配包进一对 ANSI 颜色里。

```
$ tail -f app.log | highlight -i error warn info
$ echo "abcdefghij" | highlight a b c
$ grep -i fail build.log | highlight 'org.apache.camel'
```

## 用途

`grep --color` 只能高亮一个模式；`highlight` 能处理任意数量的模式：模式比配色
多时，颜色会从第一组开始循环复用，其余输出保持原样。它对 `tail -f` 也友好：每
一行都会立即刷新。

## 依赖

- bash 或 zsh
- Perl 5（macOS 和大多数 Linux 发行版自带）
- 支持 256 色的终端

## 安装

克隆仓库，然后在 shell 配置里 source `highlight.sh`：

```sh
git clone git@github.com:qqiwei/cli-toolkit.git ~/src/cli-toolkit
echo '. ~/src/cli-toolkit/packages/highlight/highlight.sh' >> ~/.zshrc
exec zsh
```

bash 用户把同一行追加到 `~/.bashrc`，再开一个新终端。

## 用法

```
YOUR_COMMAND | highlight [-i] [-w] [-r] PATTERN...
  -i  忽略大小写（默认区分大小写）
  -w  只匹配完整单词（默认允许单词内部匹配）
  -r  把 PATTERN 当作 Perl 正则（默认按字面量）
  -h  显示帮助
```

示例：

```sh
tail -f app.log | highlight -i error warn info
grep -i fail build.log | highlight 'org.apache.camel' timeout
echo 'abcabc' | highlight a b
echo 'error warn' | highlight -r 'error|warn'
echo 'error errors' | highlight error
echo 'error errors' | highlight -w error
```

说明：

- 默认区分大小写，加 `-i` 才忽略大小写。
- 默认按字面量匹配，加 `-r` 才启用 Perl 正则。
- 默认允许单词内部匹配；加 `-w` 才要求完整单词（类似 `grep -w`），
  匹配前后不能是单词字符。可以和 `-i`、`-r` 组合。
- 每个位置按参数顺序尝试，第一个匹配的模式生效，所以把更具体的模式放前面。
- `--` 结束选项解析：`highlight -- -i` 会高亮字面量 `-i`。
- `highlight` 从 stdin 读取，所以不接管道直接运行会打印用法。
- 在终端里 `--help` 是彩色的；设置 `NO_COLOR` 会关闭颜色，
  `CLICOLOR_FORCE=1` 可以在管道里也强制彩色。
- 退出码：`0` 成功，`1` 配置/运行错误，`2` 用法错误。

## 配色

内置的是 8 组前景/背景配对：

| # | 前景 | 背景 | 效果 |
| --- | --- | --- | --- |
| 1 | 255 | 24 | 白色字 / 深蓝底 |
| 2 | 255 | 53 | 白色字 / 深紫底 |
| 3 | 255 | 23 | 白色字 / 深绿底 |
| 4 | 232 | 179 | 近黑字 / 沙色底 |
| 5 | 255 | 95 | 白色字 / 棕褐底 |
| 6 | 232 | 109 | 近黑字 / 灰蓝底 |
| 7 | 255 | 60 | 白色字 / 靛蓝底 |
| 8 | 232 | 174 | 近黑字 / 玫瑰粉底 |

可以用 `H_COLORS_FG` 和 `H_COLORS_BG` 覆盖。两者都是逗号分隔的 ANSI 序列，第 *i*
个前景和第 *i* 个背景组成第 *i* 个模式的颜色；模式比配色多时，会从第 1 组重新
循环：

```sh
export H_COLORS_FG="\
\033[0;38;5;255m,\
\033[0;38;5;255m,\
\033[0;38;5;255m,\
\033[0;38;5;232m,\
\033[0;38;5;255m,\
\033[0;38;5;232m,\
\033[0;38;5;255m,\
\033[0;38;5;232m"

export H_COLORS_BG="\
\033[48;5;24m,\
\033[48;5;53m,\
\033[48;5;23m,\
\033[48;5;179m,\
\033[48;5;95m,\
\033[48;5;109m,\
\033[48;5;60m,\
\033[48;5;174m"
```

- 写 `\033`、`\e` 或 `\x1b` 都可以。
- 只设置 `H_COLORS_FG`（或只设置 `H_COLORS_BG`）时，就只用这一个列表，不做配对。
- 两个都设置时，条目数量必须相同。
- 多出来的模式复用配色：默认配色下，第 9 个模式重新使用第 1 组颜色。

## 实现方式

shell 函数解析参数和颜色，然后把模式交给一段小的 Perl 程序。Perl 逐行读取 stdin，
在每个字符位置按顺序尝试模式（`\G` 锁定当前位置），第一个匹配输出为
`颜色 + 文本 + reset`，所以颜色不会泄漏到匹配之外。每行都会刷新，`tail -f` 能实时看到。

## 开发

```sh
bash tests/test_highlight.sh
zsh  tests/test_highlight.sh
```

测试使用固定颜色，覆盖匹配模式、参数解析、默认配色、错误处理和重复调用。
CI 会在 Ubuntu 上分别用 bash 和 zsh 跑一遍。

## 许可证

MIT，见 [LICENSE](LICENSE)。
