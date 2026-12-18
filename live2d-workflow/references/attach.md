# 把网页打点动作加到已有角色

适用于已有参数的 Zipzi v47 工程，无需另写 `rig.json`。只有 PSD 时，先制作参数和网格绑定。已有 `.cmo3` 或 `.model3.json` 时，可按 [导入说明](zipzi.md) 生成 `.zipzi` 并核对导入结果。

## 从参数表到新工程

在 live2d-workflow 目录打开 PowerShell，按 [SDK 安装说明](zipzi.md) 准备好独立环境。示例中的文件名可改，所有输出都要用新路径。

1. 读取现有模型的参数范围。

   ```powershell
   $py = ".\.zipzi-env\Scripts\python.exe"
   & $py -X utf8 .\scripts\attach_motion.py params ".\角色.zipzi" ".\param.json"
   ```

2. 打开 [打点工作台](../assets/studio.html)。先选择参考片，再在「参数打点」区读取上一步的 `param.json`。它与工作台使用的 `rig.json` 共用同一参数格式，每项依次为最小值、默认值、最大值。切换参考片或参数表会清空已有打点。
3. 选择需要的参数和时刻，逐条记录关键点。使用尚未出现的英文动作名，例如 `Wave02`。循环动作需首尾同值。点击「导出动作 JSON」，将下载的文件放到当前目录。下方用 `take.json` 代指该文件。
4. 将动作写入独立副本，再导出编辑版和运行版。

   ```powershell
   & $py -X utf8 .\scripts\attach_motion.py add ".\角色.zipzi" ".\take.json" ".\角色02.zipzi"
   & $py -X utf8 .\scripts\export_zipzi.py ".\角色02.zipzi" ".\交付02"
   ```

5. 核对 `交付02/runtime/model.model3.json` 的 `FileReferences.Motions` 和编辑版时间轴，检查新旧动作、循环接缝和运动幅度。工作台示意折线在导出时会平滑插值。继续追加时，以上一步生成的 `角色02.zipzi` 为输入，换用另一个新文件名。

## 用随包示例练一次

在对照台修改风铃曲线，动作名改为 Wave02。原有 Idle 和 Reference 已占用，必须改 JSON 内的 name，只改文件名无效。将下载的 Wave02.json 放在解压根目录，以下示例仍在 live2d-workflow 目录运行。

```powershell
$py = ".\.zipzi-env\Scripts\python.exe"
& $py -B scripts/attach_motion.py params ../示例成品/model.zipzi ../param.json
& $py -B scripts/attach_motion.py add ../示例成品/model.zipzi ../Wave02.json ../风铃追加.zipzi
& $py -B scripts/export_zipzi.py ../风铃追加.zipzi ../风铃追加01
$m = "../风铃追加01/runtime/model.model3.json"
& $py -B scripts/check_model.py $m
& $py -B scripts/review.py $m --list
& $py -B scripts/review.py $m ../复核帧01 --rig assets/demo/rig.json --clip Wave02 --fps 24 --width 384
```

预期有 3 条动作，原有 Idle 和 Reference 都还在。未更换视频时，新动作 6 秒，对应 144 帧。可用 [回读与导出视频](build.md) 的合成命令，将帧目录改为复核帧01。

## 工程兼容性

- 参数表优先使用工程的 `runtime_id`。某些 SDK 工程用带连字符的 UUID 作参数名。遇到工作台无法识别的名字，脚本会在终端显示 `Param_` 开头的别名与原参数名的对应关系。写回时使用工程内部真实参数编号，保留原始参数名。更换模型或重新导入后需重新读取参数表。
- `params` 只读取工程包。执行 `add` 时，脚本追加一条动作和一个同名动作组，重新计算文档 SHA-256，逐项对照资源校验值，并用本地 Zipzi SDK 重新打开临时副本。验证通过后才生成目标文件。请保留同目录中的 `build.py` 和 `export_zipzi.py`。
- 仅支持 v1 容器、v47 文档且无需额外必需特性的工程。无参数、重名动作或动作组、未知轨道、超出范围的数值、文档校验失败和已有目标都会被拒绝。脚本不会替未绑定的参数补做变形。重开成功后仍需在目标软件中验证实际动作。
