#!/usr/bin/env python3
"""检查或改写已在本机跑通的 ComfyUI 图生视频 API 工作流，默认离线。"""
import argparse
import json
from pathlib import Path
import re
from urllib import request
from urllib.error import HTTPError


SEEDS = {"KSampler": "seed", "KSamplerAdvanced": "noise_seed",
         "RandomNoise": "noise_seed", "SamplerCustom": "noise_seed"}
ENDPOINT = "http://127.0.0.1:8188/prompt"


def unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("JSON 有重复的键，请重新导出工作流")
    return obj


def read_graph(path):
    graph = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_object)
    if not isinstance(graph, dict) or not graph or isinstance(graph.get("nodes"), list):
        raise ValueError("请导出 API 格式 JSON，普通画布 JSON 无法使用")
    for nid, node in graph.items():
        if not (nid and isinstance(node, dict) and isinstance(node.get("class_type"), str)
                and isinstance(node.get("inputs"), dict)):
            raise ValueError("需要以节点号为键且含 class_type 和 inputs 的 API 工作流")
    return graph


def roles(graph):
    # 仅标出直连用途。中间节点可能转接或组合条件，需在原图确认。
    found = {}
    for node in graph.values():
        for key, name in (("positive", "正向"), ("negative", "负向")):
            link = node["inputs"].get(key)
            if isinstance(link, list) and len(link) == 2 and type(link[0]) in (int, str):
                found.setdefault(str(link[0]), set()).add(name)
    return found


def inspect(graph):
    connections = roles(graph)
    print("请在原工作流核实节点号。未列出输入内容或节点标题。")
    for nid, node in graph.items():
        kind = node["class_type"]
        if kind == "LoadImage":
            key, label, expected = "image", "输入图", str
        elif kind == "CLIPTextEncode":
            key, expected = "text", str
            label = "文本，" + "、".join(sorted(connections.get(nid, {"请核对正负向"})))
        elif kind in SEEDS:
            key, label, expected = SEEDS[kind], "随机种子", int
        else:
            continue
        state = "可替换" if type(node["inputs"].get(key)) is expected else "链接或非字面值，跳过"
        print(f"{nid!r}  {kind}.{key}  {label}  {state}")


def image_name(value):
    # ComfyUI 接受带 [output] 或 [temp] 的路径，不能让它们切换目录。
    parts = value.split("/")
    if (any(not part or part.endswith((" ", ".")) or part != part.strip() for part in parts)
            or re.search(r'[\\:\x00-\x1f<>|"?*]', value)
            or value.casefold().endswith(("[output]", "[temp]", "[input]"))):
        raise ValueError("--image 仅接受 input 下的相对文件名，子目录用 / 分隔")
    return value


def select_node(graph, nid, kinds):
    node = graph.get(nid)
    if not node or node["class_type"] not in kinds:
        raise ValueError("节点号不存在或类型不匹配，请先运行 inspect")
    return node


def replace(node, key, value):
    if type(node["inputs"].get(key)) is not type(value):
        raise ValueError(f"{key} 缺失、已连接或类型不符，未改写")
    node["inputs"][key] = value


def prepare(graph, args):
    if (args.seed_node is None) != (args.seed is None):
        raise ValueError("--seed-node 与 --seed 必须同时指定")
    if "负向" in roles(graph).get(args.positive_node, set()):
        raise ValueError("该文本节点直连负向输入，请单独选择正向文本节点")
    text = args.text.read_text(encoding="utf-8-sig").strip()
    if not text:
        raise ValueError("提示词文件为空")
    image = select_node(graph, args.image_node, ("LoadImage",))
    positive = select_node(graph, args.positive_node, ("CLIPTextEncode",))
    replace(image, "image", image_name(args.image))
    replace(positive, "text", text)
    if args.seed_node is not None:
        if not 0 <= args.seed < 2**64:
            raise ValueError("种子应为 0 到 2^64−1 之间的整数")
        sampler = select_node(graph, args.seed_node, SEEDS)
        replace(sampler, SEEDS[sampler["class_type"]], args.seed)
    data = (json.dumps(graph, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
    with args.output.open("xb") as f:
        f.write(data)
    print("已写入新的 API JSON。")


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise HTTPError(req.full_url, code, "拒绝重定向", headers, fp)


def submit_local(graph):
    payload = json.dumps({"prompt": graph}, allow_nan=False).encode("utf-8")
    req = request.Request(ENDPOINT, data=payload, headers={"Content-Type": "application/json"})
    opener = request.build_opener(request.ProxyHandler({}), NoRedirect())
    try:
        with opener.open(req, timeout=20) as response:
            result = json.loads(response.read(1024 * 1024))
        pid = result.get("prompt_id") if isinstance(result, dict) else None
        if isinstance(pid, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", pid):
            print("本机队列返回的 prompt_id 为", pid)
            return
    except (OSError, ValueError):
        pass
    raise ValueError("新 JSON 已保存，无法确认提交结果。请查看本机队列，避免重复提交")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="action", required=True)
    check = sub.add_parser("inspect", help="离线列出候选节点", allow_abbrev=False)
    check.add_argument("api", type=Path)
    make = sub.add_parser("prepare", help="替换指定字面值，另存新文件", allow_abbrev=False)
    make.add_argument("api", type=Path)
    make.add_argument("output", type=Path)
    make.add_argument("--image-node", required=True)
    make.add_argument("--image", required=True, help="相对于 ComfyUI/input 的图片名")
    make.add_argument("--positive-node", required=True)
    make.add_argument("--text", type=Path, required=True, help="UTF-8 正向提示词文件")
    make.add_argument("--seed-node")
    make.add_argument("--seed", type=int)
    make.add_argument("--submit-local", action="store_true",
                      help="确认已核实本机全部节点、指定模型和素材授权后，向本机队列提交一次")
    args = parser.parse_args()
    try:
        graph = read_graph(args.api)
        if args.action == "inspect":
            inspect(graph)
        else:
            prepare(graph, args)
            if args.submit_local:
                submit_local(graph)
            else:
                print("未提交，未调用 ComfyUI。")
    except FileExistsError:
        parser.error("输出文件已存在，请使用新文件名")
    except UnicodeError:
        parser.error("请使用 UTF-8 编码的 JSON 和提示词文件")
    except json.JSONDecodeError as exc:
        parser.error(f"JSON 格式错误，第 {exc.lineno} 行第 {exc.colno} 列")
    except OSError:
        parser.error("无法读取输入或写入输出，请检查文件、目录与权限")
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()

