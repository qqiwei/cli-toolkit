# drop

[English](README.md) | **简体中文**

一个很小的 shell 函数：从管道传入的多行文本里删掉指定内容。它是
[`highlight`](../highlight/README.zh-CN.md) 的反向操作——`highlight` 给匹配上色，
`drop` 直接把匹配删掉。

```
$ mark -l | grep todo | grep bbll
todo bbll tv buy milk
todo bbll tv call mom
todo bbll tv water the plants

$ mark -l | grep todo | grep bbll | drop 'todo bbll tv '
buy milk
call mom
water the plants
```

## 用途

`grep` 擅长筛选行，但没法把保留下来的行里反复出现的标签前缀去掉。`sed` 可以，
只是每次都要小心处理引号。`drop` 把模式当作普通 shell 参数接收，逐行读取 stdin，
再从每一行里把它删掉。

## 依赖

- bash 或 zsh
- Perl 5（macOS 和大多数 Linux 发行版自带）

## 安装

克隆仓库，然后在 shell 配置里 source `drop.sh`：

```sh
git clone git@github.com:qqiwei/cli-toolkit.git ~/codes/github/cli-toolkit
echo '. ~/codes/github/cli-toolkit/packages/drop/drop.sh' >> ~/.zshrc
exec zsh
```

bash 用户把同一行追加到 `~/.bashrc`，再开一个新终端。也可以同时 source
[`highlight`](../highlight/README.zh-CN.md)。

## 用法

```
YOUR_COMMAND | drop [-i] [-w] [-r] [-s] PATTERN...
  -i  忽略大小写（默认区分大小写）
  -w  只匹配完整单词（默认允许单词内部匹配）
  -r  把 PATTERN 当作 Perl 正则（默认按字面量）
  -s  删除后把连续的空格/制表符压成一个空格，并去掉行首行尾空白
  -h  显示帮助
```

每个 `PATTERN` 都会从每一行的所有出现位置删掉。默认按字面量子串匹配，所以
空格是有意义的：

```sh
# 删除一整段前缀，包括末尾那个空格。
mark -l | grep todo | grep bbll | drop 'todo bbll tv '

# 也可以分开传多个模式。
echo 'red green blue' | drop red blue

# 分开删词会留下多余空格，用 -s 清理。
echo 'todo bbll tv buy milk' | drop -s todo bbll tv
# => buy milk

# 只删完整单词，不碰更长的词。
echo 'todo todolist' | drop -w todo
# =>  todolist

# 也支持正则。
echo 'error: timeout' | drop -r '^error: '

# 忽略大小写 + 完整单词。
echo 'TODO todolist' | drop -wi todo
```

## 说明

- 默认区分大小写、按字面量匹配；`-i` 和 `-r` 可以改变这一点。
- 默认允许单词内部匹配；`-w` 要求完整单词（类似 `grep -w`），匹配前后不能是
  单词字符。可以和 `-i`、`-r` 组合。
- 引号很重要。`drop 'todo bbll tv '` 删除的是这一整段文本；`drop todo bbll tv`
  删除的是三个独立的子串，它们周围的空格会留下。需要清理多余空格时加 `-s`。
- 模式按顺序依次应用；后一个模式可以匹配前一次删除后新暴露出来的文本。
- 每一行独立处理。整行可能变成空行；行数以及末尾是否有换行都会保持不变。
- `--` 结束选项解析：`drop -- -l` 删除字面量 `-l`。
- 在终端里 `--help` 是彩色的；设置 `NO_COLOR` 会关闭颜色，
  `CLICOLOR_FORCE=1` 可以在管道里也强制彩色。
- `drop` 从 stdin 读取，所以不接管道直接运行会打印用法。
- 退出码：`0` 成功，`1` 运行错误，`2` 用法错误（包括非法正则）。

## 实现方式

shell 函数解析参数后，把模式和选项交给一段小的 Perl 程序。Perl 先把每个模式编译
一次，再逐行删除所有匹配，最后按需压缩空格并去掉行首行尾空白。每行都会立即刷新，
所以对 `tail -f` 也友好。

## 开发

```sh
bash tests/test_drop.sh
zsh  tests/test_drop.sh
```

测试覆盖字面量删除、`mark` 的典型用法、多模式、`-i`、`-w`、`-r`、`-s`、参数解析、
行结构保持、UTF-8 和错误处理。CI 会在 Ubuntu 上分别用 bash 和 zsh 跑一遍。

## 许可证

MIT，见 [LICENSE](LICENSE)。
