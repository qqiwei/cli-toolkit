# letter

[English](README.md) | **简体中文**

两个很小的 shell 函数：把文本全部转成大写或小写。文本既可以作为参数传入，也
可以从管道读入。大小写转换支持 Unicode，所以 `café` 会变成 `CAFÉ`，而不是
`CAFé`。

```
$ echo 'Hello World' | to_upper
HELLO WORLD

$ to_lower 'Hello World'
hello world
```

## 用途

`tr` 处理 ASCII 没问题，但它按字节和 locale 工作：很多系统上它不会转换带音标的
字母，甚至会破坏多字节文本。`letter` 使用 Perl 的 Unicode 大小写映射，所以在
macOS 和 Linux 上、bash 和 zsh 里行为一致。

## 依赖

- bash 或 zsh
- Perl 5（macOS 和大多数 Linux 发行版自带）

## 安装

克隆仓库，然后在 shell 配置里 source `letter_cases.sh`：

```sh
git clone git@github.com:qqiwei/cli-toolkit.git ~/codes/github/cli-toolkit
echo '. ~/codes/github/cli-toolkit/packages/letter/letter_cases.sh' >> ~/.zshrc
exec zsh
```

bash 用户把同一行追加到 `~/.bashrc`，再开一个新终端。也可以同时 source
[`highlight`](../highlight/README.zh-CN.md) 和
[`drop`](../drop/README.zh-CN.md)。

## 用法

```
usage: to_upper [--help] [--] [TEXT...]
       to_lower [--help] [--] [TEXT...]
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

## 说明

- 大小写映射支持 Unicode：`to_upper 'café straße'` 输出 `CAFÉ STRASSE`。
- 每一行独立转换。空行、行数以及末尾是否有换行都会保持不变。
- 参数优先于 stdin。两者都没有时会打印用法并以 2 退出；管道传入空内容则正常
  输出空结果。
- `--` 结束选项解析：`to_upper -- -l` 转换字面量 `-l`。
- 在终端里 `--help` 是彩色的；设置 `NO_COLOR` 会关闭颜色，
  `CLICOLOR_FORCE=1` 可以在管道里也强制彩色。
- 退出码：`0` 成功，`1` 运行错误（例如缺少 Perl），`2` 用法错误。

## 实现方式

共用的 `_letter_main` 解析参数后，把文本交给一行 Perl 程序
（`perl -CSD -pe '$_ = uc'` 或 `lc`），按 UTF-8 读入并写出。参数方式也会进入
同一条管道，所以两种输入方式的大小写映射完全一致。

## 开发

```sh
bash tests/test_letter_cases.sh
zsh  tests/test_letter_cases.sh
```

测试覆盖参数与 stdin 输入、多行和末尾无换行的保持、Unicode 大小写映射、参数
解析、彩色帮助和错误处理。CI 会在 Ubuntu 上分别用 bash 和 zsh 跑一遍。

## 许可证

MIT，见 [LICENSE](LICENSE)。
