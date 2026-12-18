"""Run from any directory with Python 3.10+. Does not install anything or generate media."""
import sys, subprocess, tempfile, json, zipfile, shutil, hashlib, unittest
from pathlib import Path
root=Path(__file__).resolve().parents[1]
skill=root/"live2d-workflow"
scripts=skill/"scripts"
demo=skill/"assets/demo"
sys.dont_write_bytecode=True
sys.path.insert(0,str(scripts))
from check_model import inspect_model
import build


def cli(*args,ok=True):
    run=subprocess.run([sys.executable,"-X","utf8","-B",*map(str,args)],capture_output=True,encoding="utf8")
    if (run.returncode==0)!=ok:raise AssertionError((run.returncode,run.stdout,run.stderr))
    return run.stdout


class TestWorkflow(unittest.TestCase):
    def test_new_rig(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)/"新角色 示例"
            cli(scripts/"flow.py","init",folder,"--source",demo/"atlas.png")
            shutil.copyfile(demo/"atlas.png",folder/"layers/01.png")
            cli(scripts/"flow.py","png",folder/"layers",folder/"rig.json")
            doc,resources=build.build(folder/"rig.json")
            self.assertEqual(len(resources),1)
            self.assertEqual(len(doc["meshes"]),1)
            cli(scripts/"flow.py","demo",folder/"work/v1","--source-only")
            cli(scripts/"flow.py","demo",folder/"work/v1","--source-only",ok=False)
            with zipfile.ZipFile(folder/"work/v1/model.zipzi") as archive:
                payload=archive.read("project.json")
                self.assertEqual(hashlib.sha256(payload).hexdigest(),json.loads(archive.read("format.json"))["document_sha256"])
                self.assertEqual(len(json.loads(payload)["document"]["motions"]),2)
            cli(scripts/"attach_motion.py","params",folder/"work/v1/model.zipzi",folder/"p.json")
            self.assertEqual(build.load(folder/"p.json")["parameters"],build.load(demo/"rig.json")["parameters"])

    def test_grid(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/"plan"
            cli(scripts/"face_grid.py",skill/"assets/face-params.json",dest)
            poses=build.load(dest/"poses.json")
            self.assertEqual(len(poses),123)
            self.assertEqual(poses["F004"],{"ParamAngleX":0,"ParamAngleY":0})
            self.assertEqual(poses["F000"],{"ParamAngleX":-20,"ParamAngleY":12})
            self.assertEqual(len(build.load(dest/"views.json")["sweeps"]),8)
            cli(scripts/"face_grid.py",demo/"rig.json",dest/"bad",ok=False)

    def test_package(self):
        report=inspect_model(root/"示例成品/export/runtime")
        self.assertEqual(report["errors"],[])
        self.assertEqual(report["stats"]["motions"],2)
        self.assertEqual(report["stats"]["parameters"],3)
        cli(root/"tests/test_model.py",scripts/"check_model.py")
        cli(root/"tests/test_i2v.py",scripts/"i2v.py")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"需要 ffmpeg 与 ffprobe")
    def test_samples(self):
        cli(root/"tests/test_video.py",scripts/"video_frames.py")

if __name__=="__main__":unittest.main(verbosity=2)
