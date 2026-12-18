"""Build a small, editable Zipzi v47 rig from aligned transparent PNG layers."""
from pathlib import Path
from itertools import product
import argparse, hashlib, json, math, re, struct, sys, uuid, zipfile


def ensure(ok, msg):
    if not ok:
        raise ValueError(msg)


def num(v):
    ensure(type(v) in (float, int) and math.isfinite(v), f"需要有限数字，收到 {v!r}")
    return float(v)


def check_id(s):
    ensure(isinstance(s, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,62}", s), f"请用英文标识符，收到 {s!r}")
    return s


def pair(a):
    ensure(len(a) == 2, "坐标应有两个数")
    return tuple(map(num, a))


def load(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def uid(s):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "layer-rig-v1/" + s))


def appearance(alpha=1):
    return dict(opacity=alpha, multiply=[1.,1.,1.], screen=[0.,0.,0.])


def initial(w,h,name):
    scale=max(w,h)/4
    doc=dict(id=uid("document"),export_settings=dict(
        pixels_per_unit=scale,bounds=[-w/2,-h/2,w/2,h/2],padding_fraction=0.,padding_pixels=0.,minimum_extent=1.),
        source_canvas=dict(width=w,height=h,origin=dict(x=w/2,y=h/2),pixels_per_unit=scale,flag=0),
        display_info=dict(origin="generated",parameters=None,parameter_groups=None,parts=None,
                          combined_parameters=None,extensions={},opaque_source_ids=None),
        pose=None,physics=None,model3_settings=dict(extensions={"Name":name},groups=None,hit_areas=None,
            layout=None,source_content=None,source_runtime_ids=None,user_data=None))
    for k in "assets meshes parts transforms parameters bindings scene_bindings expressions motions motion_groups motion_roots missing_attachments package_attachments".split():
        doc[k]=[]
    doc["parts"].append(dict(id=uid("part"),runtime_id="PartMain",name=name,parent_id="",enabled=True,draw_order=0.))
    return doc


def add_motion(d,params,m):
    name=check_id(m["name"])
    ensure(not any(g["name"].casefold()==name.casefold() for g in d["motion_groups"]),f"动作名重复 {name}")
    duration=num(m["duration"])
    fps=num(m.get("fps",30))
    ensure(0<duration<=3600 and 1<=fps<=240,"动作时长或帧率越界")
    loop=m.get("loop",False)
    ensure(isinstance(loop,bool),"loop 必须为布尔值")
    tracks=[]
    for k,pts in m["tracks"].items():
        ensure(k in params,f"动作 {name} 的 {k} 不在模型中")
        lo,rest,hi=params[k]
        pts=list(map(pair,pts))
        ensure(len(pts)>=2 and pts[0][0]==0 and abs(pts[-1][0]-duration)<1e-6,
               f"{k} 需要起点 0 和终点 {duration} 秒")
        ensure(all(p[0]<q[0] for p,q in zip(pts,pts[1:])) and all(lo<=v<=hi for t,v in pts),
               f"{k} 时间必须递增，值域 {lo} 到 {hi}")
        ensure(not loop or abs(pts[0][1]-pts[-1][1])<1e-6,f"{k} 循环首尾的值应相等")
        ref="motion/"+name+"/"+k
        keys=[dict(id=uid(ref+"/"+str(i)),time=t,value=v) for i,(t,v) in enumerate(pts)]
        tracks.append(dict(id=uid(ref),kind="curve",target=dict(kind="parameter",parameter_id=uid("p/"+k)),
            initial=keys[0],segments=[dict(end=p,curve=dict(kind="auto_smooth"),frame_step=dict(kind="off"))
                for p in keys[1:]],fade_in=0.,fade_out=0.,extensions={}))
    ensure(tracks,"没有可用的动作轨")
    clip=uid("clip/"+name)
    d["motions"].append(dict(id=clip,name=name,duration=duration,fps=fps,looping=loop,
        restricted_beziers=True,fade_in=0.,fade_out=0.,track_order=[],tracks=tracks,events=[],
        extensions={},meta_extensions={},opaque_source_ids=None))
    d["motion_groups"].append(dict(id=uid("group/"+name),name=name,
        entries=[dict(id=uid("entry/"+name),clip_id=clip,fade_in=None,fade_out=None,sound=None,extensions={})]))


def pose(points,pivot,values,alpha):
    ox,oy=pivot
    output=[]
    for x,y,u,t in points:
        a,b=x,y
        for q in values:
            rad=math.radians(q.get("rotate",0))
            c,s=math.cos(rad),math.sin(rad)
            dx=(a-ox)*q.get("sx",1)
            dy=(b-oy)*q.get("sy",1)
            a=ox+c*dx-s*dy+q.get("x",0)+q.get("bend",0)*t*t
            b=oy+s*dx+c*dy+q.get("y",0)+q.get("lift",0)*t*t
        output.append([round(a,5),round(b,5)])
    for q in values:
        alpha*=q.get("alpha",1.)
    ensure(0<=alpha<=1,"有效透明度应在 0 到 1 之间")
    return output,alpha


def safe_file(root,name):
    p=(root/name).resolve()
    ensure(not Path(name).is_absolute() and p.is_relative_to(root),f"只支持项目内的相对路径 {name}")
    return p


def build(path,extra=()):
    root=path.resolve().parent
    cfg=load(path)
    w,h=cfg["canvas"]
    ensure(all(type(n) is int and 0<n<=32768 for n in (w,h)),"画布宽高必须是正整数，最大 32768")
    d=initial(w,h,cfg.get("name","Demo"))
    params={}
    for k,limits in cfg["parameters"].items():
        check_id(k)
        lo,rest,hi=map(num,limits)
        ensure(lo<=rest<=hi and hi>lo,f"{k} 范围无效")
        params[k]=(lo,rest,hi)
        d["parameters"].append(dict(id=uid("p/"+k),runtime_id=k,name=k,minimum=lo,
            maximum=hi,default_value=rest,decimal_places=3,kind="normal",repeat=False))
    resources={}
    ids=[check_id(l["id"]) for l in cfg["layers"]]
    ensure(ids and len(ids)==len(set(ids)),"图层为空或 ID 重复")
    used=set()
    mask_graph={}
    for order,layer in enumerate(cfg["layers"]):
        k=layer["id"]
        image=safe_file(root,layer["file"])
        png=image.read_bytes()
        ensure(png[:8]==b"\x89PNG\r\n\x1a\n" and png[12:16]==b'IHDR',f"{k} 需要 PNG 图层")
        aw,ah=struct.unpack(">II",png[16:24])
        ensure(aw>0 and ah>0 and max(aw,ah)<=16384,f"{k} 纹理尺寸异常")
        if png[25] not in (4,6) and b'tRNS' not in png[:4096]:
            print(f"提示 {k} 没有明显的透明通道，请检查遮挡")
        digest=hashlib.sha256(png).hexdigest()
        rel="assets/"+digest+".png"
        aid=uid("tex/"+digest)
        if rel not in resources:
            resources[rel]=png
            d["assets"].append(dict(id=aid,name=k,content=dict(source=rel,width=aw,height=ah,sha256=digest)))
        left,top,tw,th=map(num,layer.get("rect",[0,0,aw,ah]))
        ensure(0<=left<left+tw<=aw and 0<=top<top+th<=ah,f"{k} 纹理选区越界")
        x,y=pair(layer.get("xy",[0,0]))
        width,height=pair(layer.get("size",[tw,th]))
        ensure(width>0 and height>0,f"{k} 图层尺寸无效")
        pivot=pair(layer.get("pivot",[x+width/2,y+height/2]))
        nx,ny=layer.get("grid",[2,2])
        ensure(all(type(n) is int and 1<=n<=64 for n in (nx,ny)),f"{k} grid 应为 1 至 64 的整数")
        pts=[]; uv=[]; tri=[]
        for j in range(ny+1):
            for i in range(nx+1):
                u,t=i/nx,1-j/ny
                pts.append((x+u*width,y+t*height,u,t))
                uv.append([(left+tw*u)/aw,1-(top+th*t)/ah])
                if i<nx and j<ny:
                    a=j*(nx+1)+i
                    b=a+nx+1
                    tri.extend([a,a+1,b+1,a,b+1,b] if (i+j)%2==0 else [a,a+1,b,a+1,b+1,b])
        drives=layer.get("drives",{})
        axes=[]; options=[]; neutral=[]
        count=1
        for par,raw in drives.items():
            ensure(par in params,f"{k} 引用了未知参数 {par}")
            used.add(par)
            axis=k+"/"+par
            values=sorted((float(v),item) for v,item in raw.items())
            vals=[v for v,item in values]
            lo,rest,hi=params[par]
            ensure(len(set(vals))==len(vals) and len(vals)>=2 and vals[0]==lo and vals[-1]==hi and rest in vals,
                f"{axis} 的采样必须覆盖上下限并包含默认值，实际 {vals}")
            count*=len(vals)
            ensure(count<=256 and count*len(pts)<=500000,f"{axis} 组合过多，建议拆到父变形器上")
            samples=[]; opts=[]
            for v,item in values:
                ensure(set(item)<=set("x y sx sy rotate bend lift alpha".split()),f"{axis} 有未知变形字段")
                q={key:num(val) for key,val in item.items()}
                sid=uid(axis+"/"+str(v))
                samples.append(dict(id=sid,value=v))
                opts.append((sid,q))
                if v==rest: neutral.append(q)
            axes.append(dict(id=uid(axis),parameter_id=uid("p/"+par),samples=samples))
            options.append(opts)
        def positions(vals):
            p,alpha=pose(pts,pivot,vals,num(layer.get("alpha",1)))
            for n in range(0,len(tri),3):
                (ax,ay),(bx,by),(cx,cy)=[p[m] for m in tri[n:n+3]]
                ensure((bx-ax)*(cy-ay)-(by-ay)*(cx-ax)<-1e-8,f"{k} 关键形状翻面或退化，减小参数或调整网格")
            return [[a-w/2,h/2-b] for a,b in p],alpha
        restpoints,base=positions(neutral)
        clips=layer.get("masks",[])
        ensure(all(c in ids and c!=k for c in clips),f"{k} 遮罩 ID 无效")
        mask_graph[k]=clips
        mid=uid("mesh/"+k)
        draw=100+order
        d["meshes"].append(dict(id=mid,runtime_id="Art"+k,name=k,
            texture_asset_id=dict(kind="resolved",object_id=aid),vertex_ids=list(range(len(pts))),
            base_positions=restpoints,uvs=uv,triangles=tri,part_id=uid("part"),appearance=appearance(base),
            blend_mode=0,enabled=True,double_sided=True,inverted_mask=False,masks=[uid("mesh/"+c) for c in clips],
            draw_order=draw))
        if axes:
            forms=[]
            for combo in product(*options):
                sample,qs=zip(*combo)
                pos,alpha=positions(qs)
                forms.append(dict(samples=list(sample),positions=pos,appearance=appearance(alpha),draw_order=draw))
            d["bindings"].append(dict(id=uid("binding/"+k),mesh_id=mid,axes=axes,keyforms=forms))
    def visit(k,stack):
        ensure(k not in stack,f"遮罩循环 {k}")
        for c in mask_graph[k]: visit(c,stack|{k})
    for k in ids: visit(k,set())
    ensure(used==set(params),f"参数未绑定到任何图层 {sorted(set(params)-used)}")
    for name in cfg.get("motions",[]): add_motion(d,params,load(safe_file(root,name)))
    for name in extra: add_motion(d,params,load(name))
    return d,resources


def save(d,resources,path):
    payload=dict(format="zipzi-project",format_version=47,document=d)
    raw=json.dumps(payload,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()
    fmt=dict(format="zipzi-project-package",container_version=1,document="project.json",
             document_sha256=hashlib.sha256(raw).hexdigest(),required_features=[])
    with zipfile.ZipFile(path,"x",zipfile.ZIP_DEFLATED) as z:
        z.writestr("format.json",json.dumps(fmt))
        z.writestr("project.json",raw)
        for name,data in resources.items(): z.writestr(name,data)


def run(src,out,extra=(),source_only=False):
    d,resources=build(src,extra)
    out.mkdir(exist_ok=False,parents=True)
    f=out/"model.zipzi"
    save(d,resources,f)
    print(f"已生成 {f} · {len(d['meshes'])} 网格，{len(d['parameters'])} 参数，{len(d['motions'])} 条动作")
    if not source_only:
        from export_zipzi import export
        from check_model import inspect_model
        export(f,out/"export","both")
        report=inspect_model(out/"export"/"runtime")
        (out/"check.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
        print(report["stats"])
        if report["warnings"]: print("提醒",report["warnings"])
        ensure(not report["errors"],str(report["errors"]))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("rig",type=Path)
    p.add_argument("out",type=Path,help="不存在的新目录")
    p.add_argument("--motion",type=Path,action="append",default=[],help="加一条新动作，可重复")
    p.add_argument("--source-only",action="store_true",help="只生成 .zipzi，免安装 SDK")
    a=p.parse_args()
    try: run(a.rig,a.out.absolute(),a.motion,a.source_only)
    except Exception as e:
        print("构建失败",type(e).__name__,str(e)[:650],file=sys.stderr)
        sys.exit(1)

