# 用已有 ComfyUI 工作流准备无声动作参考

本工具只修改已经在你本机跑通过的图生视频 API 工作流。请使用自有或已获授权的角色和图片，自己选定具体模型并确认授权。提前在原工作流里关闭所有音频、配乐和联网节点，确认输出为无声视频。脚本不安装模型、不下载资源，也不会替你审查自定义节点。

## 1. 找出节点号

按 [ComfyUI 官方示例](https://github.com/Comfy-Org/ComfyUI/blob/master/script_examples/basic_api_example.py) 导出 API 格式的 JSON。普通画布 JSON 不能直接使用。在工作流技能根目录运行以下命令。

```powershell
python scripts/i2v.py inspect api.json
```

列表只显示候选节点号、类型、用途和能否替换。正负向判断只查看直连输入。图里有转接、拼接或多段采样时，请在原画布上沿连线核实对应关系。

## 2. 离线生成新文件

把参考图放到本机 ComfyUI 的 `input` 目录。确认文件和中间目录都实际位于其中，避开符号链接和目录联接。把正向动作说明保存为 UTF-8 的 `prompt.txt`。以下节点号仅为示例。框选自己的角色参考图后，示例文本可直接选择 assets/prompts/ 下对应的单动作 .txt。

```powershell
python scripts/i2v.py prepare api.json NEW.json --image-node 12 --image 参考.png --positive-node 6 --text prompt.txt --seed-node 3 --seed 42
```

- `--image` 相对 `input` 填写，例如 `poses/参考.png`。脚本只写名字，不复制、上传或查找图片。
- 仅改写指定的 `LoadImage.image` 和 `CLIPTextEncode.text`。同时省略两个种子选项即可保留原种子。支持 `KSampler.seed` 及 `KSamplerAdvanced`、`RandomNoise`、`SamplerCustom` 的 `noise_seed`。
- 已连线的输入不会被拆开。目标不存在、节点不匹配或输出已存在时会停止。新文件会保留其余输入和元数据，分享前请自行检查其中的私密内容。
- 到这里全部离线。生成的文件保持 API 格式，供本机 API 使用。脚本没有安装或验证图中的模型，也没有渲染视频。

## 3. 可选的本机排队

仅当你明确选定具体模型、确认素材和模型授权、检查过每个节点可信且确实全部在本机运行，并决定立即生成无声动作参考时，才可在上面的 `prepare` 命令末尾加完整的 `--submit-local`。请给输出改用新文件名。节点本身仍可能访问外网或产生费用，无法确认时请只做离线准备。

该选项会把改写后的完整工作流提交一次到固定地址 `http://127.0.0.1:8188/prompt`。脚本禁用代理和重定向，不轮询、不重试。根据 [ComfyUI 服务端路由说明](https://docs.comfy.org/development/comfyui-server/comms_routes)，收到 `prompt_id` 表示队列已受理。请到本机 ComfyUI 查看进度和结果。若提交超时，先检查队列，避免重复生成。

拿到无声参考视频后，可用 `python scripts/video_frames.py clip.mp4 review` 抽帧，在 `review/index.html` 查看时间点，用 `review/frames.csv` 记下采纳意见。
