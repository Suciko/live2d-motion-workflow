"""完全离线，替换 urllib opener 并禁用真实连接。"""
from pathlib import Path
import tempfile, sys, json, io, contextlib, copy
from unittest.mock import patch
here=Path(__file__).resolve().parent
script=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else here.parent/"live2d-workflow/scripts/i2v.py"
sys.dont_write_bytecode=True
sys.path.insert(0,str(script.parent))
import i2v

graph={"12":{"class_type":"LoadImage","inputs":{"image":"PRIVATE.png"}},
       "6":{"class_type":"CLIPTextEncode","inputs":{"text":"PRIVATE_TEXT","clip":["4",1]}},
       "7":{"class_type":"CLIPTextEncode","inputs":{"text":"PRIVATE_NEG"}},
       "4":{"class_type":"CheckpointLoaderSimple","inputs":{"ckpt_name":"PRIVATE_MODEL"}},
       "8":{"class_type":"RandomNoise","inputs":{"noise_seed":1}},
       "3":{"class_type":"KSampler","inputs":{"positive":["6",0],"negative":["7",0],"seed":2345},"_meta":{"title":"PRIVATE_TITLE"}}}
with tempfile.TemporaryDirectory(dir=here) as tmp, patch("socket.create_connection",side_effect=AssertionError), patch.object(i2v.request,"build_opener") as build:
    d=Path(tmp)
    f=d/"api.json"
    t=d/"prompt.txt"
    out=d/"new.json"
    t.write_text("测试文字",encoding="utf8")
    def call(*args,data=graph,bad=False):
        f.write_text(json.dumps(data),encoding="utf8")
        log=io.StringIO()
        with patch.object(sys,"argv",["i2v.py",*map(str,args)]),contextlib.redirect_stdout(log),contextlib.redirect_stderr(log):
            try:
                i2v.main()
                assert not bad, log.getvalue()
            except SystemExit as exc:
                assert bad and exc.code,log.getvalue()
        assert "PRIVATE" not in log.getvalue()
        return log.getvalue()
    assert "正向" in call("inspect",f)
    call("inspect",f,data={"nodes":[],"links":[]},bad=True)
    args=["prepare",f,out,"--image-node","12","--image","子目录/参考.png","--positive-node","6","--text",t]
    for opt in [["--seed","0"],["--seed-node","8"],["--image-node","6"],["--positive-node","7"],["--submit"],["--seed-node","6","--seed","5"]]:
        call(*args,*opt,bad=True)
    for img in ("../参考.png","X:/参考.png","/tmp/1.png",r"..\x.png","file.png [output]","a//b.png","http://test", "a.png [temp]","\\foo"):
        call(*args,"--image",img,bad=True)
    for nid,field in (("6","text"),("12","image"),("3","seed")):
        linked=copy.deepcopy(graph)
        linked[nid]["inputs"][field]=["8",0]
        call(*args,"--seed-node","3","--seed","14",data=linked,bad=True)
    assert not out.exists()
    call(*args,"--seed-node","3","--seed","0")
    new=json.loads(out.read_text(encoding="utf8"))
    expected=copy.deepcopy(graph)
    expected["12"]["inputs"]["image"]="子目录/参考.png"
    expected["6"]["inputs"]["text"]="测试文字"
    expected["3"]["inputs"]["seed"]=0
    assert new==expected
    call(*args,"--submit-local",bad=True)
    assert json.loads(out.read_text(encoding="utf8"))==expected
    build.assert_not_called()
    args[2]=d/"mock.json"
    opener=build.return_value
    opener.open.return_value.__enter__.return_value.read.return_value=b'{"prompt_id":"fake-123"}'
    assert "fake-123" in call(*args,"--seed-node","8","--seed","42","--submit-local")
    handlers=build.call_args.args
    assert handlers[0].proxies=={}
    assert isinstance(handlers[1],i2v.NoRedirect)
    opener.open.assert_called_once()
    req=opener.open.call_args.args[0]
    assert req.full_url=="http://127.0.0.1:8188/prompt" and req.get_method()=="POST"
    expected["3"]["inputs"]["seed"]=2345
    expected["8"]["inputs"]["noise_seed"]=42
    assert json.loads(req.data)=={"prompt": expected}
    try:
        handlers[1].redirect_request(req,None,302,"",{},"https://example.invalid")
        raise AssertionError
    except i2v.HTTPError: pass
    print("离线测试通过，未建立连接")
