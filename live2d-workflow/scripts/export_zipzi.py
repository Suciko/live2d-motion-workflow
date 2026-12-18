"""用本地 Zipzi SDK 从一个现有工程导出 Cubism 编辑文件及运行包。"""

import argparse
import json
import shutil
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from tempfile import TemporaryDirectory


def load_sdk():
    try:
        client = version("zipzi")
        native = version("zipzi-native")
        if client != native:
            raise RuntimeError(f"SDK 版本不一致，zipzi={client}，zipzi-native={native}。")
        import zipzi
        from zipzi import values
    except (PackageNotFoundError, ImportError, OSError) as exc:
        raise RuntimeError(
            "无法加载 Zipzi 本地 SDK。请用 CPython 3.14 的独立环境安装 "
            "zipzi-native==0.8.0a2，详见 references/zipzi.md。"
        ) from exc
    print(f"Zipzi 本地 SDK {client}", flush=True)
    return zipzi, values.ExportFormat


def wait(job):
    with job as handle:
        return handle.wait(timeout=600)


def require_file(folder, name):
    if not isinstance(name, str) or not name or Path(name).anchor:
        raise ValueError(f"无效的相对文件名 {name!r}")
    folder = folder.resolve()
    path = (folder / name).resolve()
    if not path.is_relative_to(folder) or not path.is_file() or not path.stat().st_size:
        raise ValueError(f"导出文件缺失、为空或越界，{name!r}")
    return path


def check_output(folder, mode):
    if mode == "editor":
        return require_file(folder, "editor.cmo3")
    model = require_file(folder, "model.model3.json")
    refs = json.loads(model.read_text(encoding="utf-8-sig"))["FileReferences"]
    binary = require_file(folder, refs["Moc"])
    with binary.open("rb") as stream:
        if stream.read(4) != b"MOC3":
            raise ValueError("运行模型缺少 MOC3 文件头。")
    if not isinstance(refs["Textures"], list):
        raise ValueError("运行包的贴图列表格式错误。")
    for name in refs["Textures"]:
        require_file(folder, name)
    for key in ("DisplayInfo", "Physics", "Pose", "UserData"):
        if key in refs:
            require_file(folder, refs[key])
    for group in [refs.get("Expressions", []), *refs.get("Motions", {}).values()]:
        for item in group:
            require_file(folder, item["File"])
            if item.get("Sound"):
                require_file(folder, item["Sound"])
    return model


def export(project, out, mode):
    if project.suffix.lower() != ".zipzi" or not project.is_file():
        raise ValueError("请传入现有 .zipzi 工程文件。")
    if out.exists() or out.is_symlink():
        raise FileExistsError("输出路径已存在，请换一个新目录名。")
    zipzi, formats = load_sdk()
    targets = {"editor": formats.CUBISM, "runtime": formats.RUNTIME}
    modes = tuple(targets) if mode == "both" else (mode,)
    out.mkdir(parents=True, exist_ok=False)
    try:
        # SDK 会在打开的工程旁加锁，临时副本也让只读源目录可用。
        with TemporaryDirectory(prefix=".zipzi-", dir=out) as temporary:
            stage = Path(temporary).resolve()
            copy = stage / "input.zipzi"
            shutil.copyfile(project, copy)
            entries = []
            with zipzi.local() as runtime:
                session = runtime.sessions.create()
                opened = wait(session.open(copy))
                for message in opened.get("diagnostics", ()):
                    print("打开工程提示", message, file=sys.stderr)
                for key in modes:
                    print(f"正在导出 {key} …", flush=True)
                    result = wait(session.export(stage / key, targets[key]))
                    receipt = result["receipt"]
                    if not receipt.get("published"):
                        raise RuntimeError(f"{key} 未写入成功。")
                    for message in (*receipt.get("warnings", ()), *receipt.get("notices", ())):
                        print(f"{key} 提示", message, file=sys.stderr)
                    entries.append(check_output(stage / key, key).relative_to(stage))
            # 所选格式均通过检查后，保留完整目录、原始命名及导出报告。
            for key in modes:
                (stage / key).rename(out / key)
    except BaseException:
        try:
            out.rmdir()  # 只移除本次新建且仍为空的目录。
        except OSError:
            pass
        raise
    for entry in entries:
        print("已导出", out / entry)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, help="已保存的 .zipzi 工程")
    parser.add_argument("out", type=Path, metavar="OUT", help="尚未创建的输出路径")
    parser.add_argument("--mode", choices=("both", "editor", "runtime"), default="both",
                        help="默认同时导出，可单选编辑版或运行版")
    args = parser.parse_args()
    try:
        export(args.project, args.out.absolute(), args.mode)
    except Exception as exc:
        print(f"导出失败（{type(exc).__name__}）{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
