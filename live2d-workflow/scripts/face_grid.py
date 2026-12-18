"""从模型参数生成 3×3 头部姿势、八条过渡轨及眼口压力测试。"""
from pathlib import Path
import argparse, html, json, math, sys, subprocess
from types import SimpleNamespace
from zipfile import ZipFile
from attach_motion import read_project, parameters
from build import ensure, load, num
import review


def get_params(src):
    if src.suffix.lower()=='.zipzi':
        with ZipFile(src) as z:
            _,model=read_project(z)
            return parameters(model['document'])[0]
    if not src.name.lower().endswith('.model3.json'):
        return load(src)['parameters']
    zipzi,_=review.load_sdk()
    from zipzi import values as v
    with zipzi.local() as rt:
        session=rt.sessions.create()
        review.wait(session.import_project(src.absolute(),v.ImportFormat.MODEL3))
        rows=review.records(session,lambda i:v.QueryCollection(kind=v.ObjectKind.PARAMETER,offset=i,limit=64))
        return {r['runtime_id']:[r['minimum'],r['default_value'],r['maximum']] for r in rows}


def make_plan(params,a):
    ensure(a.x!=a.y and a.x in params and a.y in params,"需要已绑定的两个独立头部参数。请检查 --x、--y 或先制作 XY 绑定")
    def axes(k,cap,reverse):
        lo,z,hi=map(num,params[k])
        ensure(lo<z<hi, f"{k} 需满足最小值 < 默认值 < 最大值")
        if cap is not None:
            ensure(math.isfinite(cap) and cap>0, "测试幅度必须为正数")
            lo,hi=max(lo,z-cap),min(hi,z+cap)
        return [hi,z,lo] if reverse else [lo,z,hi]
    xs=axes(a.x,a.yaw,a.reverse_x);ys=axes(a.y,a.pitch,a.reverse_y)
    settings=[('中性',{})]
    eyes=['ParamEyeLOpen','ParamEyeROpen']
    def mid(k,t):
        lo,z,hi=map(num,params[k])
        return round(lo+(hi-lo)*t,6)
    if not a.basic:
        if all(k in params for k in eyes):
            settings += [('半眨',{k:mid(k,.45) for k in eyes}),('闭眼',{k:mid(k,0) for k in eyes})]
            settings += [('闭左眼',{eyes[0]:mid(eyes[0],0)}),('闭右眼',{eyes[1]:mid(eyes[1],0)})]
        if all(k in params for k in ('ParamEyeBallX','ParamEyeBallY')):
            for name,x,y in [('左上视线',.13,.83),('右下视线',.87,.17)]:
                settings.append((name,dict(ParamEyeBallX=mid('ParamEyeBallX',x),ParamEyeBallY=mid('ParamEyeBallY',y))))
            if all(k in params for k in eyes):
                settings.append(('斜视半眨',{**settings[-2][1],**settings[1][1]}))
        if 'ParamMouthOpenY' in params:
            q={'ParamMouthOpenY':mid('ParamMouthOpenY',.23)}
            if 'ParamMouthForm' in params: q['ParamMouthForm']=mid('ParamMouthForm',.74)
            settings.append(('小开口',q))
        if 'ParamAngleZ' in params and 'ParamAngleZ' not in [a.x,a.y]:
            settings += [('侧倾左',{'ParamAngleZ':mid('ParamAngleZ',.22)}),('侧倾右',{'ParamAngleZ':mid('ParamAngleZ',.78)})]
    rows=[];grid=[];sweeps=[]
    def push(label,x,y,extra):
        p={a.x:x,a.y:y,**extra}
        if p in rows:return rows.index(p)
        rows.append(p)
        return len(rows)-1
    for title,extra in settings:
        ids=[]
        for y in reversed(ys):
            for x in xs:ids.append(push(title,x,y,extra))
        grid.append([title,ids])
    for i,label in enumerate(['左上','抬头','右上','向左','正面','向右','左下','低头','右下']):
        if i==4:continue
        target=rows[grid[0][1][i]]
        ids=[]
        for j in range(5):
            x=xs[1]+(target[a.x]-xs[1])*j/4
            y=ys[1]+(target[a.y]-ys[1])*j/4
            ids.append(push(label,round(x,6),round(y,6),{}))
        sweeps.append([label,ids])
    return {f"F{i:03}":p for i,p in enumerate(rows)},grid,sweeps


def write_page(out,poses,grid,sweeps,a):
    rows=list(poses.values())
    options=[]
    sections=[]
    for i,(name,ids) in enumerate(grid+sweeps):
        cards=[]
        for j,idx in enumerate(ids):
            p=rows[idx]
            title=f"X {p[a.x]:g}　Y {p[a.y]:g}"
            if len(ids)==5:title=f"{j*25}% · "+title
            src=f'frames/{idx:05}.png'
            desc=html.escape(json.dumps(p,ensure_ascii=False),quote=True)
            cards.append(f'<a href="{src}" target="_blank" title="{desc}"><img src="{src}" alt="F{idx:03}"><b>{title}</b><span>F{idx:03}</span></a>')
        classes='grid' if len(ids)==9 else 'line'
        sections.append(f'<section id="s{i}" class="{classes}" '+('hidden' if i else '')+'>'+''.join(cards)+'</section>')
        options.append(f'<option value="s{i}">'+('九点 · ' if len(ids)==9 else '过渡 · ')+name+'</option>')
    page="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>头部透视检查</title>
<style>*{box-sizing:border-box}body{margin:0 auto;max-width:1500px;padding:18px;background:#0d1822;color:#d8e5ed;font:14px/1.5 system-ui,sans-serif}
header{display:flex;flex-wrap:wrap;gap:12px;align-items:center}strong{font-size:19px}select,button{color:#92efdb;border:1px solid #426173;background:#152a39;border-radius:7px;padding:8px 13px;font:inherit;cursor:pointer}section{display:grid;gap:6px;margin:auto}section[hidden]{display:none}.grid{grid-template-columns:repeat(3,1fr);max-width:1120px}.line{grid-template-columns:repeat(5,1fr)}a{background:var(--bg,#254153);text-decoration:none;color:#fff;min-width:0;border-radius:8px;overflow:hidden}a:hover{outline:2px solid #78dac9}img{display:block;width:100%;height:clamp(130px,calc((100vh - 245px) / 3),440px);object-fit:contain}.line img{height:clamp(170px,36vh,450px)}b,span{display:inline-block;background:#172e40;padding:4px 9px;font-size:12px}span{color:#88d9c5}p{color:#a3bbcc}body.large img{height:auto}@media(max-width:700px){.line{grid-template-columns:repeat(2,1fr)}span{display:none}b{font-size:10px}body{padding:8px}}</style>
<header><strong>Live2D · 九点透视</strong><select aria-label="姿态" id="mode">"""+''.join(options)+"""</select><button id="size">切换大图</button><button id="bg">切换底色</button><a href="poses.json">参数表</a></header>
<p>画面左到右，上排抬头。默认先看双眼和下巴，再看鬓发、发根与耳朵。点击任一画面查看原尺寸。过渡按参数行程取样，不代表播放速度。</p>"""+''.join(sections)+"""<script>
const mode=document.getElementById("mode");mode.onchange=()=>document.querySelectorAll('section').forEach(s=>s.hidden=s.id!==mode.value);document.getElementById("size").onclick=()=>document.body.classList.toggle("large");let c=0;document.getElementById("bg").onclick=()=>document.body.style.setProperty('--bg',['#254153','#fcfaf5','#151517'][++c%3]);
</script></html>"""
    (out/"index.html").write_text(page,encoding="utf-8")


def run(a):
    params=get_params(a.source)
    poses,grid,sw=make_plan(params,a)
    a.out.mkdir(exist_ok=False,parents=True)
    pose_file=a.out/"poses.json"
    pose_file.write_text(json.dumps(poses,ensure_ascii=False,indent=2),encoding="utf8")
    info=dict(x=a.x,y=a.y,grid=grid,sweeps=sw,images="frames/%05d.png",keys="F%03d")
    (a.out/"views.json").write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding="utf8")
    print(len(grid),"套九点，8 条过渡，共",len(poses),"个独立姿势")
    if a.core:
        ensure(a.roi and a.source.name.lower().endswith(".model3.json"),"--core 需要 --roi 和 .model3.json")
        ensure(a.core.is_file(),"需提供可信的本机 Cubism Core Web JavaScript 文件")
        subprocess.run(["node",str(Path(__file__).with_name("core_frames.cjs")),str(a.core.resolve()),
                        str(a.source.resolve()),str(a.out.resolve()),*map(str,a.roi),str(a.width)],check=True)
        write_page(a.out,poses,grid,sw,a)
        print("打开",a.out/"index.html")
    elif a.roi or a.rig:
        ensure(a.source.name.lower().endswith(".model3.json"),"要渲染请传入 .model3.json 运行入口")
        review.run(SimpleNamespace(model=a.source,out=a.out/"frames",list=False,poses=pose_file,roi=a.roi,rig=a.rig,width=a.width,fps=30))
        write_page(a.out,poses,grid,sw,a)
        print("打开",a.out/"index.html")
    else:print("未指定取景区域，仅生成参数计划",pose_file)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path,help=".model3.json、.zipzi、rig.json 或 param.json")
    p.add_argument("out",type=Path)
    p.add_argument("--x",default="ParamAngleX");p.add_argument("--y",default="ParamAngleY")
    p.add_argument("--yaw",type=float);p.add_argument("--pitch",type=float)
    p.add_argument("--reverse-x",action="store_true");p.add_argument("--reverse-y",action="store_true")
    p.add_argument("--core",type=Path,help="可选，执行本机受信任的 Cubism Core for Web，另需 Node.js 和 pngjs")
    p.add_argument("--width",type=int,default=448);p.add_argument("--basic",action="store_true",help="仅中性和过渡")
    g=p.add_mutually_exclusive_group()
    g.add_argument("--rig",type=Path);g.add_argument("--roi",nargs=4,type=float)
    try:run(p.parse_args())
    except Exception as exc:
        print("九点检查未完成",type(exc).__name__,str(exc)[:500],file=sys.stderr);sys.exit(1)

