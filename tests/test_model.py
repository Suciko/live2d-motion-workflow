"""独立验收。用法 python -B test_model.py [check_model.py]"""
from pathlib import Path
import tempfile, json, sys, zipfile, subprocess, zlib, struct
sys.dont_write_bytecode = True
here = Path(__file__).resolve().parent
script = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else next((here.parents[2]/"发布").glob("*/live2d-workflow/scripts/check_model.py"))
sys.path.insert(0, str(script.parent))
from check_model import inspect_model


def dump(x):
    return json.dumps(x, ensure_ascii=False).encode()


def chunk(tag, data):
    return struct.pack(">I",len(data)) + tag + data + struct.pack(">I",zlib.crc32(tag+data))


def test():
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR",struct.pack(">IIBBBBB",1,1,8,6,0,0,0))
           + chunk(b"IDAT",zlib.compress(bytes(5))) + chunk(b"IEND",b""))
    refs = dict(Moc="A.moc3",Textures=["图.png"])
    def model(**opts):
        return dump(dict(Version=3, FileReferences={**refs, **opts}))
    name = "入口.model3.json"
    motion = dict(Meta=dict(Duration=1,CurveCount=1,TotalPointCount=5,TotalSegmentCount=2),
                  Curves=[dict(Id="Param",Target="Parameter",Segments=[0,0,0,.5,1,1,.6,1,.7,1,1,0])])
    files = {name:model(), "A.moc3":b"MOC3"+bytes(60), "图.png":png}
    with tempfile.TemporaryDirectory(dir=here) as temp:
        folder = Path(temp)
        for key,data in files.items():
            (folder/key).write_bytes(data)
        for path in [folder,folder/name]:
            assert inspect_model(path)['errors']==[]
        (folder/name).write_bytes(model(Moc="a.moc3"))
        assert "大小写" in str(inspect_model(folder/name)['errors'])
        z = folder/"包.zip"
        def check(expected="", **repl):
            with zipfile.ZipFile(z,"w",zipfile.ZIP_DEFLATED) as archive:
                for key,data in (files|repl).items():
                    archive.writestr("子目录/"+key,data)
            result=inspect_model(z)
            if expected:
                assert expected in str(result["errors"]), result
            else:
                assert not result["errors"],result
            return result
        check()
        check("大小写",**{name:model(Moc="a.moc3")})
        check("缺少文件",**{name:model(Textures=["none.png"])})
        check("MOC3",**{"A.moc3": b"BAD!" + bytes(100)})
        check("PNG",**{"图.png":png[:-12]})
        check("JSON",**{name:b"{"})
        check("越界",**{name:model(Moc="../A.moc3")})
        check("越界",**{"../other":b"a"})
        check("盘符",**{name:model(Moc="X:/A.moc3")})
        check("冲突",**{"a.moc3":files["A.moc3"]})
        check("Value",**{name:model(Expressions=[dict(File="e.exp3.json")]),"e.exp3.json":dump(dict(Parameters=[dict(Id="Param",Value="bad")]))})
        check("VertexIndex",**{name:model(Physics="p.physics3.json"),"p.physics3.json":dump(dict(PhysicsSettings=[dict(Vertices=[{}],Input=[],Output=[dict(VertexIndex=2,Destination=dict(Id="Param"))])]))})
        def action(**meta):
            return {name:model(Motions={"":[{"File":"m.motion3.json"}]}),"m.motion3.json":dump({**motion,"Meta":motion["Meta"]|meta})}
        check(**action())
        check("Duration",**action(Duration=0))
        check("Duration",**action(Duration=.5))
        check("TotalPointCount",**action(TotalPointCount=1))
        check("TotalSegmentCount",**action(TotalSegmentCount=1))
        check("CurveCount",**action(CurveCount=2))
        report=folder/"检查.json"
        cli=subprocess.run([sys.executable,"-B",script,z,"--json",report],capture_output=True)
        assert cli.returncode==1 and json.loads(report.read_text(encoding="utf8"))==inspect_model(z)
        z.write_bytes(b"broken")
        assert inspect_model(z)["errors"]
    print("全部通过")


if __name__=="__main__":
    test()
