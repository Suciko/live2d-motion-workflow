#!/usr/bin/env python3
"""离线检查 Cubism 运行包。仅读取入口与引用文件，不解压 ZIP，不执行模型。"""
import argparse
import json
import math
import os
from pathlib import Path
import stat
import struct
import sys
import zipfile
import zlib


def require(ok, message):
    if not ok:
        raise ValueError(message)


def identifier(value):
    require(isinstance(value, str) and value.strip(), "缺少有效的名称或 Id")
    return value


def number(x):
    return type(x) in (float, int) and math.isfinite(x)


def items(value):
    require(isinstance(value, list) and all(isinstance(v, dict) for v in value),
            "应为对象数组")
    return value


def check_counts(meta, **counts):
    for name, count in counts.items():
        if name in meta:
            require(type(meta[name]) is int and meta[name] == count,
                    f"{name} 声明为 {meta[name]}，实际为 {count}")


def check_motion(doc, used):
    meta = doc["Meta"]
    duration = meta["Duration"]
    require(number(duration) and duration > 0, "Duration 必须为正数")
    if "Fps" in meta:
        require(number(meta["Fps"]) and meta["Fps"] > 0, "Fps 必须为正数")
    curves = items(doc["Curves"])
    segments, points = 0, len(curves)
    for curve in curves:
        name = identifier(curve["Id"])
        if identifier(curve["Target"]) == "Parameter":
            used.add(name)
        data = curve["Segments"]
        require(isinstance(data, list) and len(data) >= 2 and all(map(number, data)),
                f"{name} 的 Segments 无效")
        i, time = 2, data[0]
        while i < len(data):
            kind = data[i]
            require(kind in (0, 1, 2, 3), f"{name} 的曲线段类型无效")
            # 三次贝塞尔段包含两个控制点和一个终点，其余类型只有终点。
            count = 3 if kind == 1 else 1
            i += 1 + count * 2
            require(i <= len(data), f"{name} 的曲线段不完整")
            require(data[i - 2] >= time, f"{name} 的关键帧时间倒退")
            time = data[i - 2]
            points += count
            segments += 1
        require(time <= duration + 0.001, f"{name} 的关键帧超出 Duration")
    check_counts(meta, CurveCount=len(curves), TotalSegmentCount=segments,
                 TotalPointCount=points, UserDataCount=len(items(doc.get("UserData", []))))


def check_expression(doc, used):
    for param in items(doc["Parameters"]):
        name = identifier(param["Id"])
        used.add(name)
        require(number(param["Value"]), f"{name} 的 Value 无效")
        require(param.get("Blend", "Add") in ("Add", "Multiply", "Overwrite"),
                f"{name} 的 Blend 无效")


def check_physics(doc, used):
    settings = items(doc["PhysicsSettings"])
    inputs = outputs = vertices = 0
    for group in settings:
        verts = items(group["Vertices"])
        vertices += len(verts)
        for entry in items(group["Input"]):
            used.add(identifier(entry["Source"]["Id"]))
            inputs += 1
        for entry in items(group["Output"]):
            used.add(identifier(entry["Destination"]["Id"]))
            index = entry["VertexIndex"]
            require(type(index) is int and 0 < index < len(verts), "VertexIndex 越界")
            outputs += 1
    check_counts(doc.get("Meta", {}), PhysicsSettingCount=len(settings),
                 TotalInputCount=inputs, TotalOutputCount=outputs, VertexCount=vertices)
    return len(settings)


def check_png(data):
    require(data[:8] == b"\x89PNG\r\n\x1a\n", "PNG 文件头错误")
    pos, pixels = 8, False
    while pos + 12 <= len(data):
        size, tag = struct.unpack_from(">I4s", data, pos)
        end = pos + 8 + size
        require(end + 4 <= len(data), "PNG 数据截断")
        crc = zlib.crc32(memoryview(data)[pos + 4:end])
        require(crc == struct.unpack_from(">I", data, end)[0], "PNG 校验码错误")
        if pos == 8:
            require(tag == b"IHDR" and size == 13 and all(struct.unpack_from(">II", data, 16)),
                    "PNG 缺少有效尺寸")
        if tag == b"IDAT" and size:
            pixels = True
        if tag == b"IEND":
            require(pixels and size == 0, "PNG 图像数据缺失")
            return
        pos = end + 4
    raise ValueError("PNG 缺少结束块")


def relative(name):
    require(isinstance(name, str) and name.strip(), "空文件引用")
    require("\\" not in name and ":" not in name and "\0" not in name,
            "路径含反斜杠、盘符或非法字符，请使用正斜杠相对路径")
    parts = [p for p in name.split("/") if p != "."]
    require(parts and all(p and p != ".." and not p.endswith((" ", ".")) for p in parts),
            "绝对路径、越界或不可移植的路径")
    return "/".join(parts)


def linked(path):
    return bool(getattr(path.lstat(), "st_file_attributes", 0) &
                stat.FILE_ATTRIBUTE_REPARSE_POINT) or path.is_symlink()


class Package:
    def __init__(self, path, errors):
        self.root = path if path.is_dir() else path.parent
        self.archive = None
        self.files = {}
        self.models = []
        self.errors = errors
        self.folders = {}

    def index(self, path):
        if path.is_dir():
            def failed(exc):
                self.errors.append("目录读取失败，可能漏检模型")
            for base, dirs, files in os.walk(path, onerror=failed):
                dirs[:] = [d for d in dirs if not linked(Path(base, d))]
                for name in files:
                    if name.lower().endswith(".model3.json"):
                        self.models.append(Path(base, name).relative_to(path).as_posix())
        elif path.suffix.lower() == ".zip":
            self.archive = zipfile.ZipFile(path)
            for entry in self.archive.infolist():
                try:
                    key = relative(entry.filename.removesuffix("/"))
                    require(not stat.S_ISLNK(entry.external_attr >> 16), "压缩包中含符号链接")
                    if entry.is_dir():
                        continue
                    require(key.casefold() not in self.files, "重复或大小写冲突的文件名")
                    self.files[key.casefold()] = (key, entry)
                    if key.lower().endswith(".model3.json"):
                        self.models.append(key)
                except ValueError as exc:
                    self.errors.append(f"ZIP 条目 {entry.filename!r}：{exc}")
        elif path.name.lower().endswith(".model3.json"):
            self.models.append(path.name)
        require(self.models, "未找到 .model3.json 模型入口")

    def read(self, key, kind):
        limit = (64 if kind == "json" else 256) * 1024 * 1024
        if self.archive:
            found = self.files.get(key.casefold())
            require(found, "缺少文件")
            actual, entry = found
            require(actual == key, f"路径大小写不符，实际为 {actual}")
            require(entry.file_size <= limit, "文件超过单项检查上限")
            stream = self.archive.open(entry)
        else:
            current = self.root
            for part in key.split("/"):
                if current not in self.folders:
                    self.folders[current] = set(os.listdir(current))
                names = self.folders[current]
                if part not in names:
                    match = next((n for n in names if n.casefold() == part.casefold()), None)
                    raise ValueError(f"路径大小写不符，实际为 {match}" if match else "缺少文件")
                current = current / part
                require(not linked(current), "不跟随符号链接或目录联接")
            require(current.is_file(), "引用目标不是文件")
            require(current.stat().st_size <= limit, "文件超过单项检查上限")
            stream = current.open("rb")
        with stream:
            data = stream.read(limit + 1)
        require(0 < len(data) <= limit, "空文件或超过单项检查上限")
        if kind == "json":
            obj = json.loads(data.decode("utf-8-sig"))
            require(isinstance(obj, dict), "JSON 顶层必须是对象")
            return obj
        if kind == "moc":
            require(data.startswith(b"MOC3") and len(data) >= 64, "MOC3 文件头错误或文件截断")
        if kind == "png":
            check_png(data)


# 输入文件的结构、编码或压缩方式错误应写进报告，继续检查其余引用。
DATA_ERRORS = (OSError, ValueError, KeyError, TypeError, RuntimeError, OverflowError,
               EOFError, zipfile.BadZipFile, zlib.error)


def reason(exc):
    if isinstance(exc, KeyError):
        return f"缺少字段 {exc}"
    if isinstance(exc, json.JSONDecodeError):
        return f"JSON 格式错误，第 {exc.lineno} 行第 {exc.colno} 列"
    if isinstance(exc, OSError):
        return f"文件读取失败（{exc.strerror or type(exc).__name__}）"
    return str(exc) or "文件损坏"


def check_model(package, model, stats, warnings):
    base = model.rpartition("/")[0]
    doc = package.read(relative(model), "json")
    refs = doc["FileReferences"]
    require(isinstance(refs, dict), "FileReferences 必须是对象")
    known, used = set(), set()

    def inspect(name, kind, handler=None):
        try:
            path = relative(name)
            data = package.read(f"{base}/{path}" if base else path, kind)
            if handler:
                return handler(data, used)
            return data
        except DATA_ERRORS as exc:
            package.errors.append(f"{model} → {name!r}：{reason(exc)}")
            return None

    inspect(refs.get("Moc"), "moc")
    textures = refs.get("Textures")
    if not isinstance(textures, list) or not textures:
        package.errors.append(f"{model}：Textures 缺少纹理列表")
    else:
        stats["textures"] += len(textures)
        for name in textures:
            png = isinstance(name, str) and name.lower().endswith(".png")
            inspect(name, "png" if png else "file")
            if not png:
                warnings.append(f"{model}：非 PNG 纹理仅检查文件存在性和大小")
    for field in ("Pose", "UserData", "DisplayInfo"):
        if field in refs:
            obj = inspect(refs[field], "json")
            if field == "DisplayInfo" and obj is not None:
                known = {identifier(p["Id"]) for p in items(obj.get("Parameters", []))}
                stats["parameters"] += len(known)
    if "Physics" in refs:
        stats["physics_settings"] += inspect(refs["Physics"], "json", check_physics) or 0
    for entry in items(refs.get("Expressions", [])):
        stats["expressions"] += 1
        inspect(entry.get("File"), "json", check_expression)
    motions = refs.get("Motions", {})
    require(isinstance(motions, dict), "Motions 必须按动作组列出")
    for group in motions.values():
        for entry in items(group):
            stats["motions"] += 1
            inspect(entry.get("File"), "json", check_motion)
            if entry.get("Sound"):
                inspect(entry["Sound"], "file")
    for group in items(doc.get("Groups", [])):
        if group.get("Target") == "Parameter":
            require(isinstance(group.get("Ids"), list), "Groups.Ids 应为数组")
            used.update(map(identifier, group["Ids"]))
    if known and used - known:
        missing = sorted(used - known)
        warnings.append(f"{model}：显示信息未列出 {len(missing)} 个引用参数，"
                        f"请在编辑器核实（最多列 10 个）：{', '.join(missing[:10])}")


def inspect_model(path):
    """返回错误、提醒及入口与引用统计。统计数量不代表各文件运行正常。"""
    errors, warnings = [], []
    stats = dict(models=0, textures=0, motions=0, expressions=0, physics_settings=0, parameters=0)
    path = Path(path)
    package = Package(path, errors)
    try:
        require(path.exists(), "输入文件或目录不存在")
        package.index(path)
        stats["models"] = len(package.models)
        for model in sorted(package.models):
            try:
                check_model(package, model, stats, warnings)
            except DATA_ERRORS as exc:
                errors.append(f"{model}：{reason(exc)}")
    except DATA_ERRORS as exc:
        errors.append(f"无法检查运行包：{reason(exc)}")
    finally:
        if package.archive:
            package.archive.close()
    return dict(errors=errors, warnings=warnings, stats=stats)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path, help=".model3.json、模型目录或 ZIP")
    parser.add_argument("--json", type=Path, metavar="FILE", help="写出 UTF-8 检查报告")
    args = parser.parse_args()
    report = inspect_model(args.model)
    if args.json:
        try:
            require(not args.json.exists() or not args.model.exists()
                    or not args.json.samefile(args.model), "报告不得覆盖输入文件")
            require(not args.json.exists() and not args.json.is_symlink(), "报告文件已存在，请换用新路径")
            args.json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                                 encoding="utf-8")
        except (OSError, ValueError) as exc:
            parser.error(f"无法写入报告：{exc}")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    print(("入口 {models}，纹理 {textures}，动作 {motions}，表情 {expressions}，"
           "物理组 {physics_settings}，显示参数 {parameters}").format(**report["stats"]))
    for key, label in (("errors", "错误"), ("warnings", "提醒")):
        for line in report[key]:
            print(f"{label}：{line}")
    print(f"静态检查结束，{len(report['errors'])} 个错误，{len(report['warnings'])} 个提醒。"
          "请另用目标播放器验证加载和动作效果。")
    return int(bool(report["errors"]))


if __name__ == "__main__":
    raise SystemExit(main())
