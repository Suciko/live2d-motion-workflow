# 用 Zipzi 导入素材并导出 Live2D 文件

已有 `.zipzi` 工程可直接导出。只有分层 PSD、Cubism 编辑模型或完整运行包时，可先导入为新工程。脚本在本机调用 Zipzi SDK，无需启动编辑器，也不会读取编辑器中尚未保存的改动。

## 单独安装 SDK

[Zipzi 仓库](https://github.com/getzipzi/zipzi-2d)　·　[已验证版本的官方发行页](https://pypi.org/project/zipzi-native/0.8.0a2/)

以下命令在 Windows PowerShell 中执行。进入含 `scripts` 和 `references` 的目录。实测环境为 Windows x64、CPython 3.14.7、`zipzi` 与 `zipzi-native` 0.8.0a2。此版本需要 CPython 3.14。为它单独建环境，其他脚本仍可用原来的 Python。

```powershell
py -3.14 -m venv .zipzi-env
$py = ".\.zipzi-env\Scripts\python.exe"
& $py -m pip install --pre "zipzi-native==0.8.0a2"
& $py -c "from importlib.metadata import version; print(version('zipzi'), version('zipzi-native'))"
```

安装原生包会带上匹配的客户端。若提示找不到发行包，先用 `py -0p` 检查是否已安装 64 位 CPython 3.14，再检查包源是否提供该预发行版本。离线使用时，可在同平台、同版本 Python 的联网环境运行下面第一行，将下载的目录带到目标机，再在目标环境执行第二行。工作流包不附带 Python、SDK 或编辑器。

```powershell
& $py -m pip download --only-binary=:all: -d .\wheels "zipzi-native==0.8.0a2"
& $py -m pip install --no-index --find-links .\wheels "zipzi-native==0.8.0a2"
```

重新打开终端时，回到同一目录并重新设置 `$py`。通过 `& $py -c "from importlib.resources import files; print(files('zipzi') / 'docs' / 'getting-started.md')"` 可定位已安装版本的离线文档。

## 先用一个三角形验证安装

下面第一条命令使用 SDK 自带示例，生成带贴图、一个参数和三角网格的新工程，第二条命令同时导出两版。再次测试时换用新的文件名和输出目录。

```powershell
& $py -X utf8 -m zipzi.docs.recipes .\triangle.zipzi
& $py -X utf8 .\scripts\export_zipzi.py .\triangle.zipzi .\triangle_out
```

示例没有动画轨道。若自己的工程有动作，需另外核对编辑版时间轴和运行版动作清单。

## 导入为新工程

命令格式为 `python scripts/import_source.py FILE NEW.zipzi`。按输入类型选用下方一行。保留 `scripts` 目录中的两个脚本，导入脚本复用了导出脚本的 SDK 加载和等待逻辑。

```powershell
& $py -X utf8 .\scripts\import_source.py ".\分层.psd" ".\分层.zipzi"
& $py -X utf8 .\scripts\import_source.py ".\分层.psd" ".\保留蒙版.zipzi" --editable-masks
& $py -X utf8 .\scripts\import_source.py ".\triangle_out\editor\editor.cmo3" ".\编辑版回读.zipzi"
& $py -X utf8 .\scripts\import_source.py ".\triangle_out\runtime\model.model3.json" ".\运行版回读.zipzi"
```

脚本在原位置读取输入及关联文件，在临时目录中保存并重新打开工程，成功后才把新文件放到指定路径。已有目标会被拒绝。运行后查看 SDK 提示、网格和参数数量以及是否检出动作。

- **分层 PSD** 默认将位图蒙版合入透明度。若后续要单独调整位图蒙版，可使用仅适用于 PSD 的 `--editable-masks`。在两个色块图层、一个位图蒙版的测试中，默认导入得到 2 个网格，保留蒙版得到 3 个。两个工程均无参数，后续还需建模、绑定和制作动作。
- **编辑模型** 以 `.cmo3` 为入口。保留配套 `.can3` 的位置与原文件名。带动作三角形的测试中，同名 `.can3` 在旁时读到 1 个动作，单独导入 `.cmo3` 时为 0。不同模型的兼容性可能有差异，需在编辑器里逐条核对场景、曲线和时间轴。脚本不接收独立的 `.can3` 文件。
- **运行包** 选择 `.model3.json`，保留其引用的模型、贴图、动作等资源及相对路径。单独的 `.moc3` 不能作为此脚本的入口。导入可读取部分模型数据，无法保证恢复原始图层、变形器结构或全部可编辑信息。

## 导出自己的工程

命令格式为 `python scripts/export_zipzi.py project.zipzi OUT [--mode both|editor|runtime]`。将下方输入路径改为自己的工程路径，按需选择一行。每次指定一个尚不存在的输出目录。即使目录为空，脚本也会拒绝覆盖。

```powershell
& $py -X utf8 .\scripts\export_zipzi.py ".\模型.zipzi" ".\交付01" --mode both
& $py -X utf8 .\scripts\export_zipzi.py ".\模型.zipzi" ".\交付02" --mode editor
& $py -X utf8 .\scripts\export_zipzi.py ".\模型.zipzi" ".\交付03" --mode runtime
```

| 目录 | 入口 | 交付前检查 |
| --- | --- | --- |
| `editor/` | `editor.cmo3` | 在目标 Cubism Editor 里检查参数、网格、遮罩和变形。若有 `editor.can3`，一并保留并检查时间轴。 |
| `runtime/` | `model.model3.json` | 保留整个目录的文件名和相对位置。在目标播放器检查贴图、动作、表情和物理效果。 |

脚本先把工程复制到输出目录中的临时区，避免在原工程旁产生 SDK 锁文件。请预留一份工程副本和导出结果所需的空间。单项 SDK 任务超时为 600 秒。进程退出码为 0 表示已导出并通过基础检查。若只需要一版，单独导出可避免另一版的转换问题影响结果。

## 如何读检查结果

- 脚本检查编辑文件是否非空，并检查运行版入口、MOC3 文件头和清单引用的主要资源是否存在且非空。两版均保留 SDK 生成的 `export-report.json`。检查报告里的转换提示和未执行的验证项，特别是动作曲线、姿势和时间换算。基础检查无法证明目标软件能正确还原画面。
- Windows 上可能收到 `directory synchronization is not available` 警告。它表示 SDK 无法确认目录同步到存储设备。若命令成功，先重新打开文件检查，再备份或移交。
- 编辑版可能使用内嵌图集，无法恢复原始 PSD 分层历史。未制作的参数绑定、动作、表情、物理或额外贴图打包步骤不会由脚本自动补齐。保留源工程和原始图层。
