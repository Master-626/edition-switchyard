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

    def handoff(self,candidate="new",selected=()):
        f=self.root/"fixtures";self.call("fixtures",f)
        s=self.call("compare",f/"old.zip",f/(candidate+".zip"),f/"contract.json")
        aid=s["audit_id"]
        self.call("select",aid,*selected)
        self.call("export",aid,"reviewed")
        patch=self.root/"repaired.zip";proof=self.root/"report.json"
        self.call("save",aid,"reviewed","zip",patch)
        self.call("save",aid,"reviewed","report",proof)
        return (f/"old.zip",f/(candidate+".zip"),f/"contract.json",patch,proof)

    def test_require_pass_gates_partial_handoff_without_changing_default_output(self):
        args=self.handoff(selected=("switch-edition","switch-language","head-lts-en"))
        default=self.call("verify-patch",*args)
        self.assertTrue(default["valid"])
        self.assertEqual(default["counts"]["remaining"],1)
        strict=self.call("verify-patch",*args,"--require-pass",rc=3)
        self.assertEqual(strict,default)

    def test_require_pass_accepts_fully_corrected_handoff(self):
        args=self.handoff(candidate="corrected")
        default=self.call("verify-patch",*args)
        self.assertEqual(default["counts"]["remaining"],0)
        self.assertEqual(self.call("verify-patch","--require-pass",*args),default)

    def test_require_pass_still_rejects_tampered_evidence(self):
        args=self.handoff(selected=("switch-edition","switch-language","head-lts-en"))
        report=args[-1]
        doc=json.loads(report.read_bytes());doc["reaudit"]["counts"]["remaining"]=0
        report.write_text(json.dumps(doc),encoding="utf-8")
        for flags in ((),("--require-pass",)):
            with self.subTest(flags=flags):
                out=self.call("verify-patch",*args,*flags,rc=2)
                self.assertEqual(out["code"],"report_mismatch")
