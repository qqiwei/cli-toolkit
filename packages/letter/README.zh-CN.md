# letter

[English](README.md) | **简体中文**

三个很小的 shell 函数：`to_upper` / `to_lower` 把文本全部转成大写或小写（支持
参数或管道），`to_words` 从当前剪贴板里取出所有西文单词。大小写转换支持
Unicode，所以 `café` 会变成 `CAFÉ`，而不是 `CAFé`。

```
$ echo 'Hello World' | to_upper
HELLO WORLD

$ to_lower 'Hello World'
hello world

$ to_words
Hello world this is one line
```

## 用途

`tr` 处理 ASCII 没问题，但它按字节和 locale 工作：很多系统上它不会转换带音标的
字母，甚至会破坏多字节文本。`letter` 使用 Perl 的 Unicode 大小写映射，所以在
macOS 和 Linux 上、bash 和 zsh 里行为一致。

`to_words` 处理相邻的需求：复制一段中英混排的内容后，经常只想要其中的西文单词，
去掉中文、数字和标点，放在一行里。

## 依赖

- bash 或 zsh
- Perl 5（macOS 和大多数 Linux 发行版自带）
- `to_words` 还需要一个读取剪贴板的命令（macOS 用 `pbpaste`；Linux 用
  `wl-paste`、`xclip` 或 `xsel`），也可以用 `LETTER_PASTE` 指定任意输出剪贴板
  内容的命令

## 安装

克隆仓库，然后在 shell 配置里 source `letter_cases.sh`：

```sh
git clone git@github.com:qqiwei/cli-toolkit.git ~/src/cli-toolkit
echo '. ~/src/cli-toolkit/packages/letter/letter_cases.sh' >> ~/.zshrc
exec zsh
```

bash 用户把同一行追加到 `~/.bashrc`，再开一个新终端。也可以同时 source
[`highlight`](../highlight/README.zh-CN.md) 和
[`drop`](../drop/README.zh-CN.md)。

## 用法

```
usage: to_upper [--help] [--] [TEXT...]
       to_lower [--help] [--] [TEXT...]
       to_words [--help] [-L NUM]
```

传了 `TEXT` 时，参数会用空格拼起来再转换；不传则逐行转换 stdin：

```sh
to_upper 'Hello World'           # HELLO WORLD
to_lower 'Hello World'           # hello world

echo 'Hello World' | to_upper    # HELLO WORLD
printf 'One\nTwo\n' | to_lower   # one / two

# 以短横线开头的文本放在 -- 之后。
to_upper -- -l                   # -L
```

`to_words` 不接收参数。它读取当前剪贴板，把换行符替换成空格，丢掉所有不是西文
单词的内容，再用单个空格把单词连接起来：

```sh
# 剪贴板内容："Hello, 你好 world!\ndon't stop 123"
to_words                         # Hello world don't stop

# 只保留至少 5 个字母的单词。
to_words -L 5                    # Hello world don't
```

带音标的字母会保留（`café`），单词内部的撇号和连字符也会保留（`don't`、
`well-known`）。数字、中文和标点会被丢弃。`-L NUM`（或 `--limit NUM`、
`--limit=NUM`）会过滤掉少于 `NUM` 个字母的单词；`-L 0` 表示不过滤。

## 说明

- 大小写映射支持 Unicode：`to_upper 'café straße'` 输出 `CAFÉ STRASSE`。
- 每一行独立转换。空行、行数以及末尾是否有换行都会保持不变。
- 参数优先于 stdin。两者都没有时会打印用法并以 2 退出；管道传入空内容则正常
  输出空结果。
- `to_words` 固定读取剪贴板，不接受文本参数。剪贴板为空时什么都不输出并以 0
  退出。`-L`/`--limit` 按单词长度过滤，后面必须跟一个非负整数。可以用
  `LETTER_PASTE` 指定输出剪贴板内容的命令来覆盖默认读取方式（测试里也用它）。
- `--` 结束选项解析：`to_upper -- -l` 转换字面量 `-l`。
- 在终端里 `--help` 是彩色的；设置 `NO_COLOR` 会关闭颜色，
  `CLICOLOR_FORCE=1` 可以在管道里也强制彩色。
- 退出码：`0` 成功，`1` 运行错误（例如缺少 Perl 或剪贴板读取命令），`2` 用法
  错误。

## 实现方式

共用的 `_letter_main` 解析参数后，把文本交给一行 Perl 程序
（`perl -CSD -pe '$_ = uc'` 或 `lc`），按 UTF-8 读入并写出。参数方式也会进入
同一条管道，所以两种输入方式的大小写映射完全一致。

`to_words` 先通过 `pbpaste`（macOS）或 `wl-paste` / `xclip` / `xsel`（Linux）
读取剪贴板，把 `\r?\n` 换成空格，再用一小段 Perl 匹配 `\p{Latin}` 单词序列，
最后用单个空格连接输出。剪贴板内容会原样传入，所以多行文本里的真实换行也会被
正确处理。

## 开发

```sh
bash tests/test_letter_cases.sh
zsh  tests/test_letter_cases.sh
```

测试覆盖参数与 stdin 输入、多行和末尾无换行的保持、Unicode 大小写映射、剪贴板
单词提取、参数解析、彩色帮助和错误处理。CI 会在 Ubuntu 上分别用 bash 和 zsh
跑一遍。

## 许可证

MIT，见 [LICENSE](LICENSE)。
