# cli-toolkit

[English](README.md) | **简体中文**

一组相互独立的命令行小工具，放在同一个仓库里维护。每个工具在 `packages/`
下保留自己的包、测试和发布信息。

| 工具 | 命令 | PyPI 发行名 | 作用 |
| --- | --- | --- | --- |
| [`pomo`](packages/pomo/README.zh-CN.md) | `pomo` | `pomo-timer` | 番茄钟 / Flowtime 计时器：后台计时、弹窗提醒、sqlite 统计 |
| [`mark`](packages/mark/README.zh-CN.md) | `mark` | `mark-stash` | 单行备忘清单：`fzf` 选择并复制到剪贴板 |
| [`highlight`](packages/highlight/README.zh-CN.md) | `highlight` | — | 给管道输出里的多个关键词上色 |

## 安装

两个 Python 工具仍然单独发布，已有安装方式不变：

```sh
pipx install --include-deps pomo-timer
pipx install mark-stash
```

`highlight` 是一个 shell 函数，克隆本仓库后 source 即可：

```sh
git clone git@github.com:qqiwei/cli-toolkit.git ~/codes/github/cli-toolkit
echo '. ~/codes/github/cli-toolkit/packages/highlight/highlight.sh' >> ~/.zshrc
```

用法、配置和补全见各包自己的 README（英文与简体中文）。

## 仓库结构

```
cli-toolkit/
  packages/pomo/        Python 包与测试（pomo-timer）
  packages/mark/        Python 包与测试（mark-stash）
  packages/highlight/   highlight.sh 与 shell 测试
  .github/workflows/    CI 与按包的 PyPI 发布
```

每个包都是自包含的：有自己的 `pyproject.toml`（或 shell 脚本）、`README.md`、
`README.zh-CN.md`、`LICENSE` 和测试，可以单独安装、单独开发。

## 开发

在仓库根目录：

```sh
make test
```

也可以只跑某一个包：

```sh
cd packages/pomo && pipx install --include-deps --editable . && python3 -m unittest discover -s tests -v
cd packages/mark && pipx install --editable . && python3 -m unittest discover -s tests -v
cd packages/highlight && bash tests/test_highlight.sh   # 也可以：zsh tests/test_highlight.sh
```

## 发布

按包发布，使用 PyPI trusted publishing：

* `pomo`：推 `pomo-v*` tag（`publish-pomo.yml`）。
* `mark`：推 `mark-v*` tag（`publish-mark.yml`）。
* `highlight`：不打包，每次 push 跑测试。

## 许可证

MIT，见 [LICENSE](LICENSE)。
