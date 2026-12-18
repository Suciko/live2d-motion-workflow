"""离线准备新项目、检查环境、从同画布 PNG 创建静态底稿，或复现风铃。"""
from pathlib import Path
from importlib.metadata import version,PackageNotFoundError
import argparse, csv, json, platform, shutil, struct, sys
from build import run

HERE=Path(__file__).resolve().parent.parent
DEMO=HERE/"assets"/"demo"

def doctor():
    print("Python",sys.version.split()[0],platform.system(),platform.machine())
    if sys.version_info<(3,10):print("请使用 Python 3.10 或以上版本")
    print("网页和示例可离线查看。Python 基础工具不需要 pip 包。")
    for name in ("ffmpeg","ffprobe"):
        print(name, "可用" if shutil.which(name) else "未找到。抽帧时需要 FFmpeg 与 FFprobe")
    try:
        a,b=version("zipzi"),version("zipzi-native")
        print("Zipzi",a,"native",b)
        if a!=b or b!="0.8.0a2":print("与验证版不一致，请先试导出示例")
        import zipzi
        if not hasattr(zipzi,"local"):raise ImportError("local 不存在")
    except (PackageNotFoundError,ImportError,OSError):
        print("当前解释器没有匹配的 Zipzi。可先用 --source-only，完整导出见 references/zipzi.md")
    print("图生视频可选。未连接网络或本机生成服务。")

def init(out,source):
    if source and (not source.is_file() or source.suffix.lower() not in (".psd",".psb",".png",".jpg",".jpeg",".webp",".zipzi",".cmo3")):
        raise ValueError("请选择单个原画或源工程。已有运行包请完整保留目录并直接用 check_model.py")
    out.mkdir(parents=True,exist_ok=False)
    for sub in ("source","layers","refs/stills","refs/video","motion","work","review","delivery"):
        (out/sub).mkdir(parents=True)
    if source:
        dest=out/"source"/source.name
        shutil.copyfile(source,dest)
        if source.suffix.lower()==".cmo3" and source.with_suffix(".can3").is_file():
            shutil.copyfile(source.with_suffix(".can3"),dest.with_suffix(".can3"))
    with (out/"layers.csv").open("w",encoding="utf-8-sig",newline="") as f:
        csv.writer(f).writerow(["id","file","group","order_back_to_front","x","y","pivot_x","pivot_y","mask_id","hidden_area","source_or_patch","checked_poses"])
    with (out/"review"/"issues.csv").open("w",encoding="utf-8-sig",newline="") as f:
        csv.writer(f).writerow(["clip","fps","time_s","frame","parameter_values","issue","fix","retest","status"])
    (out/"任务.md").write_text("""# 制作记录

原稿放在 source，读取它的尺寸和可用图层。原件保持不变。先记现有素材，再按动作补缺。

- 角色与使用场景
- 可使用的图像或视频工具、素材发送范围
- 输入画布和角色左右约定
- 目标动作、表情、角度和最想保留的细节
- 目标播放器和工程格式
- 无视频时采用的姿势图，或 refs/video 下选中的无声参考
- 当前可回退版本、下一项验收

## 进度
- [ ] source 原图与 layers 图层可按原位置还原，layers.csv 记录遮挡和来源
- [ ] refs 静帧或视频标注通过，work 分版本保存工程
- [ ] 正脸、两侧和对角线的转头加眨眼及视线通过
- [ ] motion 动作里的长发、肩袖、脚底、道具联系正确
- [ ] review 记录复测结果，delivery 分开交付编辑文件和运行包
""",encoding="utf-8")
    print("新项目",out)

def png_rig(folder,out):
    files=sorted((f for f in folder.iterdir() if f.is_file() and f.suffix.lower()==".png"),key=lambda f:f.name.casefold())
    if not files:raise ValueError("文件夹里没有独立的透明 PNG 图层")
    if out.is_symlink() or out.exists():raise FileExistsError("请选择新的 rig.json 名称")
    size=None;layers=[]
    for i,f in enumerate(files,1):
        with f.open("rb") as s:hdr=s.read(26)
        if not hdr.startswith(b"\x89PNG\r\n\x1a\n") or len(hdr)<26:raise ValueError(f.name+" PNG 文件头无效")
        dim=struct.unpack(">II",hdr[16:24])
        if not size:size=dim
        if size!=dim:raise ValueError(f.name+" 与首张画布不同。裁边素材请按手册填写 xy、size 与 pivot")
        if hdr[25] not in (4,6):print("请确认透明背景",f.name)
        layers.append(dict(id=f"Layer{i:03}",file=f.resolve().relative_to(out.parent.resolve()).as_posix(),
                           xy=[0,0],grid=[2,2],drives={}))
    data=dict(name="Artwork",canvas=size,parameters={},layers=layers,motions=[])
    with out.open("x", encoding="utf-8") as s:json.dump(data,s,ensure_ascii=False,indent=2)
    print(len(layers),"层。按文件名从后往前排列。此时是静态底稿，先校对层序，再做绑定。")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    cmd=p.add_subparsers(dest="action",required=True)
    cmd.add_parser("doctor",help="检查当前环境")
    i=cmd.add_parser("init",help="建立新角色项目");i.add_argument("out",type=Path);i.add_argument("--source",type=Path)
    i=cmd.add_parser("png",help="同尺寸图层生成 rig.json");i.add_argument("folder",type=Path);i.add_argument("out",type=Path)
    i=cmd.add_parser("demo",help="构建风铃");i.add_argument("out",type=Path);i.add_argument("--source-only",action="store_true")
    a=p.parse_args()
    if a.action=="doctor":doctor()
    if a.action=="init":init(a.out,a.source)
    if a.action=="png":png_rig(a.folder,a.out)
    if a.action=="demo":run(DEMO/"rig.json",a.out.absolute(),[DEMO/"reference.json"],a.source_only)

if __name__=="__main__":
    try:main()
    except Exception as e:
        print("操作未完成",type(e).__name__,str(e)[:490],file=sys.stderr)
        sys.exit(1)

