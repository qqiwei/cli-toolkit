# caff

[English](README.md) | **简体中文**

经典 `caff` 小工具的 fzf 版本：在模糊搜索出来的进程里选一个或多个，然后让
Mac 保持不休眠，直到所有选中的进程退出（`caffeinate -i -w PID`）。

```
$ caff opencode
# fzf 打开并预填 "opencode"；Tab 选中多个，Enter 开始等待
caff: keeping the system awake until PID 4210 4388 exits...
caff: all selected processes have exited, restoring normal sleep
```

## 用途

`caffeinate -i -w PID` 只能盯一个 PID，而用 `pgrep` 查 PID 又不方便，尤其是
同时跑着好几个相似的进程时。`caff` 先列出 `PID PPID COMMAND`，让你模糊搜索、
多选，再等待选中的进程退出。

## 依赖

- macOS（需要 `caffeinate`）
- bash 或 zsh
- `fzf`

## 安装

克隆仓库，然后在 shell 配置里 source `caff.sh`：

```sh
git clone git@github.com:qqiwei/cli-toolkit.git ~/src/cli-toolkit
echo '. ~/src/cli-toolkit/packages/caff/caff.sh' >> ~/.zshrc
exec zsh
```

bash 用户把同一行追加到 `~/.bashrc`，再开一个新终端。
[`filepath`](../filepath/README.zh-CN.md) 选择器使用同样的 fzf 按键。

## 用法

```
caff [--help] [PATTERN...]
```

- 不带 `PATTERN` 时，fzf 显示所有进程。
- 带参数时，参数用空格拼接后预填到 fzf 查询框。fzf 里空格分隔的词是 AND
  关系，所以 `caff python node` 会预填 `python node`，只显示同时匹配两个词的
  进程。选完仍然要进入 fzf 界面，可以先调整查询再选择。

fzf 界面按键：

| 按键 | 动作 |
| --- | --- |
| Enter | 保持系统不休眠，直到选中的进程退出 |
| Tab | 选中当前进程并下移一行（多选） |
| Ctrl+A | 选中所有匹配的进程并确认 |
| Esc | 取消（退出码 130） |

```sh
caff                    # 从所有进程里选
caff opencode           # 预填 "opencode"
caff python node        # 同时匹配两个词
caff "Visual Studio Code"
```

## 说明

- 等待是按选中的 PID 进行的：每个选中的行都会执行一次
  `caffeinate -i -w PID`。如果进程重启换了 PID，不会继续跟踪，需要重新选。
- 已经退出的进程会被跳过，所以命令可能立即返回。
- 进程列表来自 `ps -Ao pid=,ppid=,command=`。
- 在终端里 `--help` 是彩色的；设置 `NO_COLOR` 会关闭颜色，
  `CLICOLOR_FORCE=1` 可以在管道里也强制彩色。
- 退出码：`0` 成功，`1` 运行错误（缺少 `fzf` / `caffeinate`），`2` 用法错误，
  `130` 取消。

## 开发

```sh
bash tests/test_caff.sh
zsh  tests/test_caff.sh
```

测试用假的 `ps`、`fzf` 和 `caffeinate`，所以也能在 Linux CI 上跑，覆盖查询
预填、多选、等待提示和错误处理。

## 许可证

MIT，见 [LICENSE](LICENSE)。
