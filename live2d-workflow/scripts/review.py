"""通过 Zipzi 回读 .model3.json，逐帧渲染动作或一组命名参数姿势。"""
from pathlib import Path
import sys, argparse, json, math, shutil
from contextlib import contextmanager
from tempfile import TemporaryDirectory
from export_zipzi import load_sdk, wait


def records(session,query):
    offset=0
    while True:
        page=session.query(query(offset)).value
        yield from (r["value"] for r in page["records"])
        offset=page["next_offset"]
        if offset is None:break


@contextmanager
def model_input(src,geometry,group=None):
    """Only copy resources needed for sampling. Never rewrite the original manifest."""
    if not geometry and not group:
        yield src.absolute()
        return
    src=src.resolve()
    manifest=json.loads(src.read_text(encoding="utf-8-sig"))
    old=manifest["FileReferences"]
    refs={k:old[k] for k in ("Moc","Textures","DisplayInfo") if k in old}
    if group:
        matches=old.get("Motions",{}).get(group)
        if not matches:raise ValueError("动作组不存在，请按 model3.json 的 Motions 键填写 --group")
        refs["Motions"]={group:[{"File":m["File"]} for m in matches]}
    files=[refs["Moc"],*refs["Textures"]]
    if "DisplayInfo" in refs:files.append(refs["DisplayInfo"])
    if group:files.extend(x["File"] for x in refs["Motions"][group])
    with TemporaryDirectory(prefix="model-check-") as tmp:
        target=Path(tmp).resolve()
        for name in set(files):
            path=Path(name)
            item=(src.parent/path).resolve()
            if path.anchor or ".." in path.parts or not item.is_relative_to(src.parent) or not item.is_file():
                raise ValueError("无效或越界的文件 "+name)
            dst=target/path
            dst.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(item,dst)
        entry=target/"review.model3.json"
        entry.write_text(json.dumps({"Version":3,"FileReferences":refs},ensure_ascii=False),encoding="utf-8")
        yield entry


def run(args):
    zipzi, _=load_sdk()
    from zipzi import values as v
    from zipzi.docs import recipes
    with model_input(args.model,bool(args.poses),getattr(args,"group",None)) as model, zipzi.local(observation_texture_rgba_bytes=192*1024*1024) as rt:
        session=rt.sessions.create()
        wait(session.import_project(model,v.ImportFormat.MODEL3))
        motions=list(records(session,lambda i:v.QueryMotionSummaries(offset=i,limit=64)))
        params={r["runtime_id"]:r for r in records(session,lambda i:v.QueryCollection(kind=v.ObjectKind.PARAMETER,offset=i,limit=64))}
        if args.list:
            for m in motions: print(m["name"],round(m["duration"],4), "s")
            for k,p in params.items():print(k,p["minimum"],p["default_value"],p["maximum"])
            return
        if args.out is None:raise ValueError("请指定新输出目录")
        if args.rig:
            w,h=json.loads(args.rig.read_text(encoding="utf-8-sig"))["canvas"]
            roi=(-w/2,-h/2,w/2,h/2)
        elif args.roi:roi=tuple(args.roi)
        else:raise ValueError("请传 --rig rig.json 或 --roi 左 下 右 上（模型坐标）")
        w=roi[2]-roi[0];h=roi[3]-roi[1]
        if min(w,h)<=0 or not 64<=args.width<=2048 or not 1<=args.fps<=60:raise ValueError("尺寸或帧率无效")
        height=max(2,round(args.width*h/w/2)*2)
        if height>3072:raise ValueError("画面过高，请减小 --width")
        view=v.ObservationView(width=args.width,height=height,roi=roi,texture_policy=v.ObservationTexturePolicyOriginal())
        if args.poses:
            poses=json.loads(args.poses.read_text(encoding="utf-8-sig"))
            data=[];labels=list(poses)
            for name,pose in poses.items():
                values={}
                for k,x in pose.items():
                    if k not in params:raise ValueError(f"{name} 参数 {k} 不存在")
                    p=params[k]
                    if not p["minimum"]<=x<=p["maximum"]:raise ValueError(f"{name} 参数 {k} 超出值域")
                    values[p["id"]]=x
                data.append(values)
            def batch(seq):return v.SampleInputParameters(values=tuple(seq))
        else:
            found=[m for m in motions if m["name"]==args.clip]
            if len(found)!=1:raise ValueError("请通过 --list 确认动作名，或用 --poses poses.json")
            dur=found[0]["duration"]
            a=args.start; b=dur if args.seconds is None else min(dur,a+args.seconds)
            if not 0<=a<b:raise ValueError("起始时间或时长无效")
            n=math.ceil((b-a)*args.fps-1e-6)
            if n>1800:raise ValueError("一次最多 1800 帧，请用 --seconds 或降低 --fps")
            data=[a+i/args.fps for i in range(n)];labels=[round(t,6) for t in data]
            def batch(seq):return v.SampleInputClip(clip=found[0]["id"],unit=v.MotionTimeUnit.SECONDS,times=tuple(seq))
        if not 1<=len(data)<=1800:raise ValueError("检查姿势数量应在 1–1800")
        args.out.mkdir(exist_ok=False,parents=True)
        log={}
        size=max(1,min(10 if len(params)>80 else 24,16000000//(args.width*height)))
        for i in range(0,len(data),size):
            seq=data[i:i+size]
            with session.observe(batch(seq),view) as job:
                job.wait(timeout=180)
                with job.blob() as blob:frames=list(recipes.observation_packets(recipes.read_all(blob)))
            if len(frames)!=len(seq):raise ValueError("回读帧数不匹配")
            for j,(_,png) in enumerate(frames):
                filename=f"{i+j:05d}.png"
                (args.out/filename).write_bytes(png)
                log[filename]=labels[i+j]
        (args.out/"frames.json").write_text(json.dumps(log,ensure_ascii=False,indent=2),encoding="utf8")
        print(len(data),"帧，输出目录",args.out)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("model",type=Path);p.add_argument("out",type=Path,nargs="?")
    m=p.add_mutually_exclusive_group(required=True)
    m.add_argument("--list",action="store_true");m.add_argument("--poses",type=Path);m.add_argument("--clip")
    view=p.add_mutually_exclusive_group()
    view.add_argument("--rig",type=Path);view.add_argument("--roi",type=float,nargs=4)
    p.add_argument("--group",help="大模型仅加载这一个动作组，按 Motions 键填写")
    p.add_argument("--width",type=int,default=512);p.add_argument("--fps",type=int,default=12)
    p.add_argument("--start",type=float,default=0);p.add_argument("--seconds",type=float)
    try:run(p.parse_args())
    except Exception as exc:
        print("回读失败",type(exc).__name__,str(exc)[:480],file=sys.stderr)
        sys.exit(1)

