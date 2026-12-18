"""将 PSD、Cubism 模型或运行包导入为新 Zipzi 工程。"""

import argparse
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from export_zipzi import load_sdk, wait


def source_format(source, editable_masks):
    if not source.is_file():
        raise FileNotFoundError("找不到输入文件，请检查路径。")
    name = source.name.lower()
    if name.endswith(".psd"):
        return "PSD_EDITABLE_MASKS" if editable_masks else "PSD"
    if editable_masks:
        raise ValueError("--editable-masks 仅适用于 PSD。")
    if name.endswith(".cmo3"):
        return "CUBISM"
    if name.endswith(".model3.json"):
        return "MODEL3"
    raise ValueError("请选择 .psd、.cmo3 或 .model3.json 文件。")


def show_messages(result):
    for key in ("warnings", "diagnostics"):
        for message in result.get(key, ()):
            print("SDK 提示", message, file=sys.stderr)


def import_source(source, destination, editable_masks=False):
    kind = source_format(source, editable_masks)
    if destination.suffix.lower() != ".zipzi":
        raise ValueError("目标文件名必须以 .zipzi 结尾。")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("输出路径已存在，请换一个新文件名。")
    zipzi, _ = load_sdk()
    from zipzi import values as v

    destination.parent.mkdir(parents=True, exist_ok=True)
    # import_project 原位读取模型及相对路径资源。只在临时目录保存、重开工程。
    with TemporaryDirectory(dir=destination.parent, prefix=".zipzi-") as directory:
        project = Path(directory).resolve() / destination.name
        with zipzi.local() as runtime:
            session = runtime.sessions.create()
            result = wait(session.import_project(source.absolute(), getattr(v.ImportFormat, kind)))
            show_messages(result)
            if result.get("kind") != "imported":
                raise RuntimeError("SDK 未确认导入成功。")
            receipt = wait(session.save(project))
            show_messages(receipt)
            if not receipt.get("published"):
                raise RuntimeError("SDK 未确认保存成功。")
        with zipzi.local() as runtime:
            check = runtime.sessions.create()
            show_messages(wait(check.open(project)))
            summary = check.query(v.QuerySummary()).value
            motions = check.query(v.QueryCollection(kind=v.ObjectKind.MOTION, offset=0, limit=1))
            has_motion = bool(motions.value["records"])
        # 在同一文件系统中发布。即使另一个进程刚好写入同名文件也不会覆盖。
        if os.name == "nt":
            project.rename(destination)
        else:
            os.link(project, destination)
    print("已保存并重开验证", destination)
    print(f"素材 {summary['assets']}，网格 {summary['meshes']}，参数 {summary['parameters']}，"
          f"动作{'已检出' if has_motion else '未检出'}。")
    if kind == "CUBISM":
        print("请保留原始 .can3 并单独核对时间轴。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, metavar="FILE", help="源文件或运行包入口")
    parser.add_argument("destination", type=Path, metavar="NEW.zipzi", help="新工程文件名")
    parser.add_argument("--editable-masks", action="store_true",
                        help="PSD 导入时将位图蒙版保留为可编辑网格")
    args = parser.parse_args()
    try:
        import_source(args.source, args.destination.absolute(), args.editable_masks)
    except Exception as exc:
        print(f"导入失败（{type(exc).__name__}）{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
