# Live2D Motion Workflow

一套从立绘分层、九点透视校正到动作回读的中文工作流。可以交给 Codex 按步骤做，也能直接用离线网页和脚本。

**[下载便携包](https://github.com/Suciko/live2d-motion-workflow/releases/latest)　·　[先读我](先读我.md)　·　[Codex 技能入口](live2d-workflow/SKILL.md)**

![在离线工作台对照参考动作与模型回读](preview.jpg)

## 最值得先做的两件事

**拆图前试一下模型的精准编辑能力。** 从原 PSD 取能用的层。需要补图时，用同一束刘海、被挡住的虹膜和折袖各试一次。原位还原不过关就换策略。本例用 Nano Banana 3 网页编辑，流程也可用于其他经使用者选定并通过实测的模型。附 [27 份可复制的拆件提示词](live2d-workflow/assets/banana) 和 [试选方法](live2d-workflow/references/model-choice.md)。

**把转头问题拆到能量出来。** 先做 X、Y 各三档的九个姿势，再看斜角、眨眼、视线、侧倾和回程。从运行包按真实参数范围取样，检查近侧眼突然上抬、脸颊先滑出去、下巴拉长及鬓发脱节。打开地标工具，选两个独立锚点，记录眼角和脸缘残差。详见 [正交投影与斜角补正](live2d-workflow/references/face.md)、[批量测试](live2d-workflow/references/grid.md)。

## 从哪里开始

下载后完整解压，双击 **使用手册.html** 或 **开始.html**。三个离线网页直接打开，无需安装运行库。GitHub 文件预览里不会运行 HTML。

| 任务 | 离线入口 | 说明 |
|---|---|---|
| 原图与透明部件对齐、查白边 | live2d-workflow/assets/register.html | [分件对位与坐标导出](live2d-workflow/references/register.md) |
| 同角度叠图与量点 | live2d-workflow/assets/landmarks.html | [脸形、近眼和鬓角的误差](live2d-workflow/references/landmarks.md) |
| 参考片与实机回读对照、打关键点 | 开始.html | [动作采样](live2d-workflow/references/motion.md) |
| 现成 PSD、Cubism 或 Zipzi 工程 | Python 3.14 + Zipzi | [导入导出](live2d-workflow/references/zipzi.md) · [追加动作](live2d-workflow/references/attach.md) |
| 分层 PNG、网格和关键形状 | 透明 PNG + rig.json | [构建与回读](live2d-workflow/references/build.md) · [角色绑定手册](live2d-workflow/references/rigging.md) |
| 本地可生成无声视频 | 自选的本地模型与既有工作流 | [ComfyUI 可选对接](live2d-workflow/references/comfy.md) |

## 试跑

在包根目录打开终端。下列命令只在本机运行，Python 3.10 及以上即可。最后一条只生成检查计划。

```shell
python -B live2d-workflow/scripts/flow.py doctor
python -B live2d-workflow/scripts/check_model.py 示例成品/export/runtime
python -B live2d-workflow/scripts/flow.py demo wind01 --source-only
python -B live2d-workflow/scripts/face_grid.py live2d-workflow/assets/face-params.json face01
```

**想直接看结果**，打开示例成品里的 editor.cmo3 或 model.model3.json。风铃包含两条 6 秒参数动画。完整的模型导入、追加动作、编辑版和运行版导出使用 [Zipzi 0.8.0a2](https://pypi.org/project/zipzi-native/0.8.0a2/)。视频取帧用 FFmpeg 和 FFprobe。可选的快速姿势检测需自己提供可信的 Cubism Core for Web，并准备 Node.js 和 pngjs。

## 能力边界

- 这是分阶段制作工具。单张未分层图片仍需补全遮挡、确定支点和遮罩、精修人物关键形状。通用构建器可生成已定义网格与曲线的模型，不能凭一张图推断完整人物绑定。
- 参考视频用于观察相位和接触时刻。对照台的参数是人工选择的，不做自动面捕，也不会把生成的视频当作可编辑模型输出。
- 离线网页不发送图片或视频。网页图像编辑需要单独选择服务并控制上传范围。ComfyUI 适配器默认只改写本地工作流副本，明确附带 --submit-local 才会请求本机服务。
- 仓库只带独立风铃样例，不包含制作案例的角色资产、第三方人设、音乐、模型权重、官方编辑器或 SDK。请使用有权处理的素材，第三方软件按其许可使用。
- [验收记录与限制](验证说明.md)　·　[协作方法](live2d-workflow/references/agents.md)　·　[演出和交付](live2d-workflow/references/showcase.md)
