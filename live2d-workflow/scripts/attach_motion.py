"""从现有 Zipzi v47 工程提取参数表，或把打点动作加入独立副本。"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from uuid import UUID
from zipfile import ZIP_DEFLATED, ZipFile

from build import add_motion, ensure, num


def unique(pairs):
    obj = dict(pairs)
    ensure(len(obj) == len(pairs), "JSON 出现重复字段。")
    return obj


def read_project(z):
    names = z.namelist()
    ensure(len(set(names)) == len(names), "工程压缩包有重名条目。")
    fmt = json.loads(z.read("format.json"), object_pairs_hook=unique)
    ensure(fmt.get("format") == "zipzi-project-package" and fmt.get("container_version") == 1
           and fmt.get("document") == "project.json" and fmt.get("required_features") == [],
           "只支持无额外必需特性的 Zipzi v1 容器。")
    raw = z.read("project.json")
    ensure(hashlib.sha256(raw).hexdigest() == fmt["document_sha256"], "工程文档校验和不匹配。")
    payload = json.loads(raw, object_pairs_hook=unique)
    ensure(payload.get("format") == "zipzi-project" and payload.get("format_version") == 47,
           "只支持 Zipzi v47 工程，请另存为兼容版本。")
    d = payload["document"]
    for key in ("parameters", "motions", "motion_groups", "motion_roots", "assets"):
        ensure(isinstance(d.get(key), list), f"不支持的工程结构 {key}")
    return fmt, payload


def parameters(d):
    ranges, ids, seen = {}, {}, set()
    for p in d["parameters"]:
        ref = p["id"]
        token = UUID(ref).hex
        key = p["runtime_id"]
        ensure(isinstance(key, str) and key and key not in seen and ref not in ids.values(),
               f"参数标识缺失或重复 {key!r}")
        seen.add(key)
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,62}", key) or key in {"constructor", "toString"}:
            key = "Param_" + token
            print(f"工作台参数 {key} 对应 {p.get('name', ref)}")
        ensure(key not in ids, f"参数别名冲突 {key}")
        lo, mid, hi = map(num, (p["minimum"], p["default_value"], p["maximum"]))
        ensure(lo <= mid <= hi and lo < hi, f"参数范围无效 {key}")
        ranges[key], ids[key] = [lo, mid, hi], ref
    ensure(ranges, "工程没有可用参数，请先完成参数绑定。")
    return ranges, ids


def insert(d, ranges, ids, take):
    ensure(isinstance(take.get("tracks"), dict), "动作缺少 tracks 对象。")
    name = take["name"]
    for items in (d["motions"], d["motion_groups"]):
        ensure(all(row["name"].casefold() != name.casefold() for row in items),
               f"已有同名动作或动作组 {name}，请更改新动作名。")
    # build 使用模板 UUID。已有工程的参数标识须以文档为准。
    temp = {"motions": [], "motion_groups": []}
    add_motion(temp, ranges, take)
    clip = temp["motions"][0]
    group = temp["motion_groups"][0]
    for key, track in zip(take["tracks"], clip["tracks"], strict=True):
        track["target"]["parameter_id"] = ids[key]
    for key in ("motions", "motion_groups"):
        ensure(all(row["id"] != temp[key][0]["id"] for row in d[key]),
               "新动作与已有标识冲突，请更改动作名。")
    d["motions"].append(clip)
    d["motion_groups"].append(group)


def write_copy(src, project, fmt, payload):
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
    fmt["document_sha256"] = hashlib.sha256(raw).hexdigest()
    resources = {}
    with ZipFile(project, "x", ZIP_DEFLATED, compresslevel=1) as dst:
        dst.writestr("format.json", json.dumps(fmt, ensure_ascii=False))
        dst.writestr("project.json", raw)
        for name in src.namelist():
            if name in ("format.json", "project.json"):
                continue
            digest = hashlib.sha256()
            with src.open(name) as source, dst.open(name, "w") as target:
                while chunk := source.read(1024 * 1024):
                    digest.update(chunk)
                    target.write(chunk)
            resources[name] = digest.hexdigest()
    for asset in payload["document"]["assets"]:
        content = asset.get("content")
        if content and "sha256" in content:
            ensure(resources.get(content["source"]) == content["sha256"], "源素材校验失败。")
    with ZipFile(project) as check:
        ensure(check.read("project.json") == raw, "副本工程回读失败。")
        ensure(json.loads(check.read("format.json")) == fmt, "副本格式回读失败。")
        for name, digest in resources.items():
            with check.open(name) as stream:
                ensure(hashlib.file_digest(stream, "sha256").hexdigest() == digest,
                       f"副本资源校验失败 {name}")


def verify_sdk(project):
    from export_zipzi import load_sdk, wait
    zipzi, _ = load_sdk()
    with zipzi.local() as runtime:
        session = runtime.sessions.create()
        result = wait(session.open(project))
        ensure(result["kind"] == "opened", "SDK 无法重新打开副本。")
        for warning in result.get("diagnostics", ()):
            print("SDK 提示", warning, file=sys.stderr)


def run(args):
    dest = args.out.absolute()
    ensure(args.source.suffix.lower() == ".zipzi", "请选择 .zipzi 工程。")
    ensure(not dest.exists() and not dest.is_symlink(), "目标已存在，请换用新文件名。")
    with ZipFile(args.source) as src:
        fmt, payload = read_project(src)
        d = payload["document"]
        ranges, ids = parameters(d)
        if args.command == "params":
            ensure(dest.suffix.lower() == ".json", "参数表请使用 .json 扩展名。")
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("x", encoding="utf-8") as fp:
                json.dump({"parameters": ranges}, fp, ensure_ascii=False, indent=2)
            print(f"已读取 {len(ranges)} 个参数", dest)
            return
        ensure(dest.suffix.lower() == ".zipzi", "输出必须是新 .zipzi 文件。")
        take = json.loads(args.take.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
        insert(d, ranges, ids, take)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=dest.parent, prefix=".zipzi-") as tmp:
            project = Path(tmp).resolve() / dest.name
            write_copy(src, project, fmt, payload)
            verify_sdk(project)
            if os.name == "nt":
                project.rename(dest)
            else:
                os.link(project, dest)
    print(f"已加入动作 {take['name']}，工程共 {len(d['motions'])} 条动作", dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command, description in (("params", "读取工作台参数表"), ("add", "向副本追加一条动作")):
        sub = commands.add_parser(command, help=description)
        sub.add_argument("source", type=Path, metavar="FILE.zipzi")
        if command == "add":
            sub.add_argument("take", type=Path, metavar="take.json")
        sub.add_argument("out", type=Path, metavar="NEW.zipzi" if command == "add" else "param.json")
    try:
        run(parser.parse_args())
    except Exception as exc:
        print(f"处理失败（{type(exc).__name__}）{exc}", file=sys.stderr)
        sys.exit(1)
