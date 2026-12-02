import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

class CommandHandoff(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
    def call(self,*args,rc=0):
        r=subprocess.run([sys.executable,"-m","edition_switchyard","-w",str(self.root/"desk"),*map(str,args)],capture_output=True,encoding="utf-8")
        self.assertEqual(r.returncode,rc,(r.stdout,r.stderr));return json.loads(r.stdout or r.stderr)
    def test_partial_repair_and_detached_readback(self):
        f=self.root/"fixtures";self.call("fixtures",f);s=self.call("demo");aid=s["audit_id"]
        self.assertEqual(self.call("gate",rc=3)["counts"]["remaining"],4)
        r=self.call("routes","--only","repairable");ids=[x["id"] for x in r["checks"]];self.assertEqual(len(ids),3)
        staged=self.call("select",aid,*ids,"--revision",s["revision"])
        self.call("select",aid,"--revision",s["revision"],rc=2)
        self.call("export",aid,"reviewed","--revision",staged["revision"])
        patch=self.root/"new-build.zip";proof=self.root/"report.json"
        self.call("save",aid,"reviewed","zip",patch);self.call("save",aid,"reviewed","report",proof)
        self.call("save",aid,"reviewed","zip",patch,rc=2)
        r=self.call("verify-patch",f/"old.zip",f/"new.zip",f/"contract.json",patch,proof)
        self.assertEqual(r["counts"]["remaining"],1)
        r=self.call("compare",f/"old.zip",patch,f/"contract.json")
        self.assertNotEqual(r["audit_id"],aid);self.assertEqual(self.call("gate",rc=3)["counts"]["remaining"],1)
        self.call("compare",f/"old.zip",f/"corrected.zip",f/"contract.json")
        self.assertEqual(self.call("gate")["counts"]["remaining"],0)
        self.assertEqual(self.call("activate",aid)["counts"]["remaining"],4)
    def test_invalid_inputs_do_not_replace_active_review(self):
        f=self.root/"fixtures";self.call("fixtures",f);s=self.call("demo")
        (f/"bad.zip").write_bytes(b"not an archive")
        self.call("compare",f/"bad.zip",f/"new.zip",f/"contract.json",rc=2)
        self.call("recover");self.assertEqual(self.call("routes")["audit_id"],s["audit_id"])
