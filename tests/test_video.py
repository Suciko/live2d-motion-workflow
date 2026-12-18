from pathlib import Path
import tempfile, csv, subprocess, sys, json
here=Path(__file__).resolve().parent
script=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else here.parent/"live2d-workflow/scripts/video_frames.py"
with tempfile.TemporaryDirectory(dir=here) as temp:
    folder=Path(temp)
    video=folder/"小 片段.mp4"
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=size=320x180:duration=1.25:rate=24","-c:v","mpeg4",video],check=True)
    def test(name,*args,bad=False):
        out=folder/name
        job=subprocess.run([sys.executable,"-X","utf8","-B",script,video,out,*args],capture_output=True)
        print(job.returncode,(job.stdout or job.stderr).decode("utf8").strip().splitlines()[-1])
        assert (job.returncode!=0)==bad
        if bad: return
        rows=list(csv.DictReader((out/"frames.csv").open(encoding="utf8")))
        html=(out/"index.html").read_text(encoding="utf8")
        assert str(folder) not in html and "https://" not in html and 'type="range"' in html
        for row in rows:
            assert (out/row["file"]).is_file() and row["file"] in html and not row["accept"] and not row["note"]
        return [float(row["time_s"]) for row in rows]
    assert test("默认")==[0,.25,.5,.75,1]
    test("默认",bad=True)
    assert test("片段","--start",".5","--seconds",".5","--fps","8","--width","480")==[.5,.625,.75,.875]
    test("超限","--fps","nan",bad=True)
    test("末尾","--start","2",bad=True)
    assert test("单帧","--start","1.19")==[1.19]
