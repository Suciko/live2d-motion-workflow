#!/usr/bin/env python3
"""用本机 FFprobe 和 FFmpeg 生成无声参考帧、CSV 和离线联系表。"""
import argparse
import csv
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile


def run(command, timeout):
    try:
        return subprocess.run(command, check=True, capture_output=True,
                              timeout=timeout).stdout
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.decode("utf-8", "replace").strip().splitlines()
        message = detail[0] if detail else f"退出码 {exc.returncode}"
        raise ValueError(f"{Path(command[0]).stem} 处理失败，{message}") from exc
    except subprocess.TimeoutExpired as exc:
        raise ValueError("视频处理超时，请检查文件或缩短片段") from exc


def probe(source):
    result = run(["ffprobe", "-v", "error", "-protocol_whitelist", "file",
                  "-select_streams", "V:0", "-show_entries",
                  "stream=width,height,duration:format=duration", "-of", "json",
                  str(source)], 30)
    info = json.loads(result)
    tracks = info.get("streams", [])
    if not tracks or not tracks[0].get("width") or not tracks[0].get("height"):
        raise ValueError("找不到可用的视频轨道")
    for section in (tracks[0], info.get("format", {})):
        duration = section.get("duration")
        if duration not in (None, "N/A") and float(duration) > 0:
            return float(duration)
    return None


HTML = """<!doctype html>
<html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>动作参考帧</title>
<style>
* {box-sizing:border-box}
body {margin:0;color:#f1f5fa;background:#151b23;font:16px/1.6 system-ui,sans-serif}
header {background:#202a38;padding:12px 4vw;position:sticky;top:0;display:flex;
        flex-wrap:wrap;align-items:center;justify-content:space-between;gap:.5rem}
a {color:#96ddff}
main {display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,var(--size,280px)),1fr));
      gap:1rem;padding:1rem 4vw}
figure {margin:0;background:#202a38;border-radius:8px;overflow:hidden}
img {width:100%;display:block}
figcaption {padding:.4rem .7rem;font-variant-numeric:tabular-nums}
input {vertical-align:middle;accent-color:#96ddff}
</style>
<header><strong>动作参考帧</strong>
<label>缩放 <input type="range" min="120" max="1200" step="20" value="280"
oninput="document.documentElement.style.setProperty('--size',this.value+'px')"></label>
<a href="frames.csv" download>下载标注表</a></header>
<main>
"""


def write_index(folder, frames, start, fps):
    with (folder / "frames.csv").open("x", encoding="utf-8", newline="") as table, \
            (folder / "index.html").open("x", encoding="utf-8") as page:
        writer = csv.writer(table)
        writer.writerow(["file", "time_s", "accept", "note"])
        page.write(HTML)
        for i, frame in enumerate(frames):
            name = frame.relative_to(folder).as_posix()
            seconds = f"{start + i / fps:.6f}"
            writer.writerow([name, seconds, "", ""])
            title = f"#{i + 1:03d} · {float(seconds):.3f} 秒"
            page.write(f'<figure><a href="{name}"><img src="{name}" alt="{title}" '
                       f'loading="lazy"></a><figcaption>{title}</figcaption></figure>\n')
        page.write("</main></html>\n")


def extract(args):
    source = args.source.resolve()
    if not source.is_file():
        raise ValueError("请输入本地视频文件")
    for tool in ("ffprobe", "ffmpeg"):
        if not shutil.which(tool):
            raise ValueError(f"找不到 {tool}，请将 FFmpeg 的 bin 目录加入 PATH")
    if not math.isfinite(args.start) or args.start < 0:
        raise ValueError("起点秒数必须是非负有限数")
    if not 0 < args.seconds <= 60 or not 0.1 <= args.fps <= 60:
        raise ValueError("片段应大于 0 且至多 60 秒，帧率应在 0.1 到 60 之间")
    if not 64 <= args.width <= 1920:
        raise ValueError("宽度应在 64 到 1920 像素之间")
    duration = probe(source)
    length = args.seconds if duration is None else min(args.seconds, duration - args.start)
    if length <= 0:
        raise ValueError("起点已到达或超过视频末尾")
    count = max(1, math.ceil(length * args.fps - 1e-9))
    if count > 240:
        raise ValueError("最多取 240 帧，请降低帧率或缩短片段")
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise ValueError("输出目录已有内容，请选择新的目录或空目录")
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        folder = Path(tmp)
        images = folder / "frames"
        images.mkdir()
        # CSV 记录从原片起点计算的采样时间，变帧率视频可能重复取到同一帧。
        filters = (f"fps={args.fps}:start_time=0:round=up:eof_action=pass,"
                   f"scale={args.width}:1920:force_original_aspect_ratio=decrease")
        run(["ffmpeg", "-nostdin", "-v", "error", "-n", "-protocol_whitelist", "file",
             "-ss", str(args.start), "-t", str(length), "-i", str(source),
             "-map", "0:V:0", "-an", "-sn", "-dn", "-map_metadata", "-1",
             "-vf", filters, "-frames:v", str(count), "-q:v", "3",
             str(images / "%06d.jpg")], 180)
        frames = sorted(images.glob("*.jpg"))
        if not frames:
            raise ValueError("所选时间段没有可用画面，请调整起点或时长")
        write_index(folder, frames, args.start, args.fps)
        for name in ("frames", "frames.csv", "index.html"):
            (folder / name).rename(out / name)
        return len(frames)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, metavar="SOURCE", help="本地视频")
    parser.add_argument("out", type=Path, metavar="OUT", help="新目录或空目录")
    parser.add_argument("--start", type=float, default=0, help="起点秒数，默认 0")
    parser.add_argument("--seconds", type=float, default=4, help="时长，默认 4 秒，最多 60 秒")
    parser.add_argument("--fps", type=float, default=4, help="每秒采样数，默认 4，总计最多 240 帧")
    parser.add_argument("--width", type=int, default=768, help="最大宽度，默认 768，高度最多 1920")
    try:
        count = extract(parser.parse_args())
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"已生成 {count} 张参考帧。打开 index.html 预览，在 frames.csv 标记 accept 和 note。")


if __name__ == "__main__":
    main()
