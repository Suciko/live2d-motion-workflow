# 从 PNG 建底稿，导出后回读

下例以 live2d-workflow 目录为当前路径。python 用于基础工具。PowerShell 的 $py 变量应指向已安装匹配 Zipzi SDK 的 Python，详见 [安装与导出](zipzi.md)。目录名每次递增，避免覆盖前一次结果。

## 1　先跑通风铃

```powershell
python scripts/flow.py doctor
python scripts/flow.py demo ../风铃源码01 --source-only
```

不装 SDK 也能得到 model.zipzi。随附风铃是独立绘制的静音教学模型，三层共用一张透明图集。观察硬质铃罩与纸条的相位差，适合理解发根与发梢如何分开处理。assets/demo/atlas.svg 是图集源，实际构建读 atlas.png。Idle 和 Reference 两条曲线分别写在 idle.json 和 reference.json。命令行默认不会调用生成服务。

```powershell
$py = ".\.zipzi-env\Scripts\python.exe"
& $py -B scripts/flow.py demo ../风铃完整01
python scripts/check_model.py ../风铃完整01/export/runtime --json ../检查01.json
```

打开 export/editor/editor.cmo3，看同名 .can3。运行版从 export/runtime/model.model3.json 加载。示例应得到 1 个模型、1 纹理、2 个动作、3 个参数。风铃运动是参数动画，物理组与表情数为 0。两版工程会保留导出报告。若只想验现有模型，check_model.py 也接受运行包 ZIP 或入口文件。清单不包含显示信息时，显示参数数没有代表性。

## 2　新角色先对位

```powershell
python scripts/flow.py init ../角色01 --source "../角色原画.png"
# 先把透明分件放进 ../角色01/layers，再执行下一行
python scripts/flow.py png ../角色01/layers ../角色01/rig.json
```

同尺寸透明 PNG 按文件名从后向前，推荐 010_back、020_body、030_front，合成后先比对原画。该步骤只写入图层清单。请把 Layer001 等改成有含义的英文 ID，补上支点和参数。裁边小图按原坐标手填，不要把它们统一拉满画布。PSD 可以直接 [导入](zipzi.md)，不用逐层转 PNG。单张未拆的立绘要先读 [拆件](layers.md)。

## 3　填写 rig.json

最短的弯曲例子如下。假设一绺头发已保存为独立 80 × 310 的透明 PNG，根部在图片上边。把它摆到 1024 × 2048 原画的指定位置，先用参数拖动试验。

```json
{
  "name": "LockTest",
  "canvas": [1024, 2048],
  "parameters": {"ParamLock": [-1, 0, 1]},
  "layers": [{
    "id": "Lock",
    "file": "layers/lock.png",
    "xy": [320, 400],
    "pivot": [360, 400],
    "grid": [3, 12],
    "drives": {"ParamLock": {
      "-1": {"bend": -32, "lift": -3},
      "0": {},
      "1": {"bend": 40, "lift": -5}
    }}
  }],
  "motions": []
}
```

- canvas 和 xy 均以左上为原点，向右、向下为正。file 在 rig.json 所在目录内。rect 可从同一张图集取 [左, 上, 宽, 高]，缺省取整张图。size 是摆放后的宽高，默认同选区。pivot 是原画布绝对坐标，默认图层中心。后列图层覆盖先列图层。masks 是裁切源图层 ID 数组。
- grid 表示横纵格数。drives 里每个参数至少包含最小、最大和默认采样。parameters 的范围依次为 [最小, 默认, 最大]。默认采样通常写 {}。参数名用实际运行 ID。x、y 为位移，rotate 是画面顺时针角度，sx、sy 是缩放倍率，alpha 乘以图层初始透明度。bend、lift 在上边缘为零，沿图层高度的平方逐步增加水平和垂直位移。适合根在上端的发束，留白会改变弯曲分布，横向尾巴需单独布点。
- 同一图层的多轴变换按 drives 的书写顺序作用，脚本会组合所有轴采样。组合数按乘法增大。这里限制每层 256 个组合和 50 万个采样顶点。超过时先拆问题域或改用父级变形器。脚本只检查明确写出的关键形状翻面，参数之间仍需逐帧复验。眼睑完全闭合不应把整个网格压到零高度。
- 这是常规矩形网格的起步工具，不能自行推断脸部体积、人物解剖、遮挡补图、精细网格或物理。大角色优先用 PSD 和编辑器分区布点、图集打包。此处生成的是 Zipzi v47 格式，已测 SDK 0.8.0a2，不保证将来格式不变。

## 4　把动作写进模型

使用对照台，或手写相对秒数与参数值。例如将下面内容保存到 角色01/motion/Look.json。动作名唯一；时间严格递增，首键 0，末键等于 duration。loop 为 true 时首末值相同。notes 为对照记录，导出时不转成模型事件。

```json
{"name":"Look","duration":2,"fps":30,"loop":true,
 "tracks":{"ParamLock":[[0,0],[0.45,0.9],[1.28,-0.7],[2,0]]}}
```

```powershell
& $py -B scripts/build.py ../角色01/rig.json ../角色01/work/v01 --motion ../角色01/motion/Look.json
```

--motion 可重复。同一动作不要同时放在 motions 和 --motion。已有工程无需重建，使用 [追加动作](attach.md)。

## 5　从运行版回读

```powershell
$m = "../风铃完整01/export/runtime/model.model3.json"
& $py -B scripts/review.py $m --list
& $py -B scripts/review.py $m ../姿势01 --rig assets/demo/rig.json --poses assets/demo/poses.json
& $py -B scripts/review.py $m ../风铃帧01 --rig assets/demo/rig.json --clip Reference --fps 24 --width 384
ffmpeg -n -v error -framerate 24 -i "../风铃帧01/%05d.png" -an -vf "pad=ceil(iw/2)*2:ceil(ih/2)*2" -c:v libx264 -pix_fmt yuv420p "../回读01.mp4"
```

review.py 通过 Zipzi 重新导入导出的 .model3.json。--rig 只读取居中坐标的画布尺寸。原点有偏移时改用 --roi 左 下 右 上，例如 --roi -256 -320 256 320，按模型坐标给值。B 片使用与回读帧相同的 FPS。--start 和 --seconds 可选短段，每次最多 1800 帧，含起点不含终点。逐帧结果里的 frames.json 将 PNG 文件名映射到姿势或时间。脚本读动作曲线，不能代替目标播放器中的物理叠加、表情、实时面捕和官方编辑器实际拖参。

检查报告若显示 SDK 未执行某些框架级测试，应原样保留。重点看曲线烘焙、纹理和遮罩。先重放同一组参数，再在目标播放器切换动作，排查自动眨眼和口型驱动的干扰。
