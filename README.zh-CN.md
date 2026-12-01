# cli-toolkit

[English](README.md) | **简体中文**

一组相互独立的命令行小工具，放在同一个仓库里维护。每个工具在 `packages/`
下保留自己的包、测试和发布信息。

| 工具 | 命令 | PyPI 发行名 | 作用 |
| --- | --- | --- | --- |
| [`pomo`](packages/pomo/README.zh-CN.md) | `pomo` | `pomo-timer` | 番茄钟 / Flowtime 计时器：后台计时、弹窗提醒、sqlite 统计 |
| [`mark`](packages/mark/README.zh-CN.md) | `mark` | `mark-stash` | 单行备忘清单：`fzf` 选择并复制到剪贴板 |
| [`clipboard`](packages/clipboard/README.zh-CN.md) | `clipboard` | `clipboard-stash` | 基于 fzf 的剪贴板历史，支持多行文本 |
| [`highlight`](packages/highlight/README.zh-CN.md) | `highlight` | — | 给管道输出里的多个关键词上色 |
| [`drop`](packages/drop/README.zh-CN.md) | `drop` | — | 从管道传入的多行输出里删除指定内容 |
| [`filepath`](packages/filepath/README.zh-CN.md) | `filepath` / `fp` | — | 基于 fzf 的文件路径选择器：多选、复制到剪贴板、用 VS Code 打开 |
| [`caff`](packages/caff/README.zh-CN.md) | `caff` | — | 用 fzf 选择进程，让 Mac 保持不休眠直到它们退出 |
| [`letter`](packages/letter/README.zh-CN.md) | `to_upper` / `to_lower` / `to_words` | — | 转换文本大小写，或从剪贴板提取西文单词 |

## 安装

Python 工具仍然单独发布，已有安装方式不变：

```sh
pipx install --include-deps pomo-timer
pipx install mark-stash
pipx install clipboard-stash
```

`highlight`、`drop`、`letter` 和 `caff` 都是 shell 函数，克隆本仓库后 source
即可：

```sh
git clone git@github.com:qqiwei/cli-toolkit.git ~/src/cli-toolkit
echo '. ~/src/cli-toolkit/packages/highlight/highlight.sh' >> ~/.zshrc
echo '. ~/src/cli-toolkit/packages/drop/drop.sh' >> ~/.zshrc
echo '. ~/src/cli-toolkit/packages/letter/letter_cases.sh' >> ~/.zshrc
echo '. ~/src/cli-toolkit/packages/caff/caff.sh' >> ~/.zshrc
```

`filepath` 也是 shell 函数，source 后即可使用 `filepath` 命令和 `fp` 别名：

```sh
echo '. ~/src/cli-toolkit/packages/filepath/filepath.sh' >> ~/.zshrc
```

用法、配置和补全见各包自己的 README（英文与简体中文）。

## 仓库结构

```
cli-toolkit/
  packages/common/      共享 fzf 选择器源码（同步到 mark/clipboard）
  packages/pomo/        Python 包与测试（pomo-timer）
  packages/mark/        Python 包与测试（mark-stash）
  packages/clipboard/   Python 包与测试（clipboard-stash）
  packages/highlight/   highlight.sh 与 shell 测试
  packages/drop/        drop.sh 与 shell 测试
  packages/filepath/    filepath.sh 与 shell 测试
  packages/caff/        caff.sh 与 shell 测试
  packages/letter/      letter_cases.sh 与 shell 测试
  .github/workflows/    CI 与按包的 PyPI 发布
```

每个包都是自包含的：有自己的 `pyproject.toml`（或 shell 脚本）、`README.md`、
`README.zh-CN.md`、`LICENSE` 和测试，可以单独安装、单独开发。

## 开发

在仓库根目录：

```sh
make test
```

`packages/common/picker.py` 是 `mark` 和 `clipboard` 共用的 fzf 选择器。修改后
运行 `make sync-picker` 刷新两个包里的副本（`make check-picker` 会检查是否一致，
已包含在 `make test` 里）。

也可以只跑某一个包：

```sh
cd packages/pomo && pipx install --include-deps --editable . && python3 -m unittest discover -s tests -v
cd packages/mark && pipx install --editable . && python3 -m unittest discover -s tests -v
cd packages/clipboard && pipx install --editable . && python3 -m unittest discover -s tests -v
cd packages/highlight && bash tests/test_highlight.sh   # 也可以：zsh tests/test_highlight.sh
cd packages/drop && bash tests/test_drop.sh             # 也可以：zsh tests/test_drop.sh
cd packages/filepath && bash tests/test_filepath.sh     # 也可以：zsh tests/test_filepath.sh
cd packages/letter && bash tests/test_letter_cases.sh   # 也可以：zsh tests/test_letter_cases.sh
cd packages/caff && bash tests/test_caff.sh            # 也可以：zsh tests/test_caff.sh
```

## 发布

按包发布，使用 PyPI trusted publishing：

* `pomo`：推 `pomo-v*` tag（`publish.yml`）。
* `mark`：推 `mark-v*` tag（`publish.yml`）。
* `clipboard`：推 `clipboard-v*` tag（`publish.yml`）。
* `highlight`：不打包，每次 push 跑测试。
* `drop`：不打包，每次 push 跑测试。
* `filepath`：不打包，每次 push 跑测试。
* `letter`：不打包，每次 push 跑测试。
* `caff`：不打包，每次 push 跑测试。

## 许可证

MIT，见 [LICENSE](LICENSE)。
