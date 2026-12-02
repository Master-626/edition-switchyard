"""Workspace and evidence checks; all source inputs are static local fixture bytes."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from edition_switchyard.fixtures import archive, contract_bytes
from edition_switchyard.store import Desk, StoreError, verify_export


class DeskStoreTests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup)
        self.root=Path(self.t.name)/"Proof desk"
        self.d=Desk(self.root)
        self.old,self.new,self.contract=archive("old"),archive("new"),contract_bytes()
        self.s=self.d.create(self.old,self.new,self.contract)
        self.id=self.s["audit_id"]
        self.ids=sorted(v["id"] for v in self.s["report"]["edits"])

    def code(self,expected,fn,*args,**kwargs):
        with self.assertRaises(StoreError) as cm:fn(*args,**kwargs)
        self.assertEqual(expected,cm.exception.code)

    def test_selection_is_explicit_atomic_and_revision_bound(self):
        self.assertEqual(self.s["selected"],[])
        self.code("invalid_selection",self.d.select,self.id,[self.ids[0],"return-to-lts"])
        self.assertEqual(self.d.state()["revision"],0)
        self.assertEqual(self.d.select(self.id,self.ids[:2],if_revision=0)["revision"],1)
        self.assertEqual(Desk(self.root).state()["selected"],self.ids[:2])
        self.code("stale_revision",self.d.select,self.id,[],if_revision=0)
        self.assertEqual(self.d.select(self.id,self.ids[:2])["revision"],1)
        self.assertEqual(self.d.select(self.id,[])["selected"],[])

    def test_all_three_proposals_still_show_unrepairable_journey(self):
        self.d.select(self.id,self.ids)
        meta=self.d.export(self.id,name="three")
        self.assertEqual(meta["status"],"needs_work")
        self.assertEqual(meta["before_remaining"],4)
        self.assertEqual(meta["remaining"],1)
        self.assertEqual([v["id"] for v in meta["remaining_checks"]],["return-to-lts"])
        out=self.d.file(self.id,"three","zip");doc=self.d.file(self.id,"three","report")
        self.assertEqual(hashlib.sha256(out).hexdigest(),meta["hashes"]["candidate.zip"])
        self.assertEqual(verify_export(self.old,self.new,self.contract,out,doc)["counts"]["new_pass"],6)
        self.assertEqual((self.d.audits/self.id/"release.zip").read_bytes(),self.new)
        reloaded=self.d.create(self.old,out,self.contract)
        self.assertNotEqual(reloaded["audit_id"],self.id)
        self.assertEqual(reloaded["report"]["counts"]["remaining"],1)
        self.assertEqual(reloaded["selected"],[])

    def test_empty_and_partial_plans_do_not_apply_the_rest(self):
        meta=self.d.export(self.id,name="empty")
        self.assertEqual(meta["remaining"],4)
        self.assertEqual(self.d.file(self.id,"empty","zip"),self.new)
        self.d.select(self.id,self.ids[:1]);m=self.d.export(self.id,name="one")
        self.assertEqual(m["remaining"],3)
        self.assertEqual(json.loads(self.d.file(self.id,"one","report"))["selected"],self.ids[:1])
        self.assertEqual(self.d.file(self.id,"empty","zip"),self.new)
        self.code("export_exists",self.d.export,self.id,name="ONE")
        self.code("invalid_name",self.d.export,self.id,name="../other")
        self.code("invalid_artifact",self.d.file,self.id,"one","raw")

    def test_new_inputs_never_reuse_approval_and_damaged_snapshots_cannot_activate(self):
        self.d.select(self.id,self.ids[:1])
        self.assertEqual(self.d.create(self.old,self.new,self.contract)["selected"],self.ids[:1])
        copy=self.d.create(self.old,self.new,self.contract+b" ")
        self.assertNotEqual(copy["audit_id"],self.id);self.assertEqual(copy["selected"],[])
        fixed=self.d.create(self.old,archive("corrected"),self.contract)
        self.assertEqual(fixed["report"]["counts"]["remaining"],0)
        (self.d.audits/self.id/"release.zip").write_bytes(self.old)
        self.code("stale_inputs",self.d.activate,self.id)
        self.assertEqual(self.d.state()["audit_id"],fixed["audit_id"])
        self.code("stale_inputs",self.d.export,self.id,name="cannot")

    def test_proof_does_not_trust_summary_or_a_sibling_file(self):
        self.d.select(self.id,self.ids)
        m=self.d.export(self.id,name="publication")
        data=self.d.file(self.id,"publication","zip");report=self.d.file(self.id,"publication","report")
        d=json.loads(report);d["reaudit"]["counts"]["remaining"]=0
        self.code("report_mismatch",verify_export,self.old,self.new,self.contract,data,json.dumps(d).encode())
        self.code("candidate_mismatch",verify_export,self.old,self.new,self.contract,self.new,report)
        self.code("report_mismatch",verify_export,self.old,self.new,self.contract+b" ",data,report)
        (self.root/m["report"]).write_bytes(b'{}')
        for kind in ("zip","report"):self.code("damaged_export",self.d.file,self.id,"publication",kind)

    def test_invalid_and_linked_workspace_inputs_fail_closed(self):
        self.code("invalid_json",self.d.create,self.old,self.new,b'{"x":1,"x":2}')
        dest=self.root/"saved-audits"
        self.d.audits.rename(dest)
        if os.name=="nt":
            import _winapi
            _winapi.CreateJunction(str(dest),str(self.d.audits))
        else:self.d.audits.symlink_to(dest,target_is_directory=True)
        self.code("unsafe_path",self.d.state)

    def child(self,code):
        return subprocess.run([sys.executable,"-c",code,str(self.root),self.id],capture_output=True,timeout=30)

    def test_process_death_preserves_committed_plan_and_published_candidate(self):
        p=self.child("""
import os,sys
from edition_switchyard.store import Desk
d=Desk(sys.argv[1]);os.replace=lambda *a:os._exit(81)
d.select(sys.argv[2],['switch-edition'])
""")
        self.assertEqual(p.returncode,81,p.stderr)
        self.assertEqual(self.d.state()["selected"],[])
        self.assertEqual(len(self.d.recover()),1)
        self.d.select(self.id,["switch-edition"])
        p=self.child("""
import os,sys
import edition_switchyard.store as store
d=store.Desk(sys.argv[1]);old=store.sync
def stop(path):
    if path.name=='exports':os._exit(82)
    old(path)
store.sync=stop
d.export(sys.argv[2],name='retained')
""")
        self.assertEqual(p.returncode,82,p.stderr)
        report=json.loads(self.d.file(self.id,"retained","report"))
        self.assertEqual(report["reaudit"]["counts"]["remaining"],3)
        self.assertEqual(len(self.d.recover()),1)
        self.assertEqual(self.d.recover(),[])
        self.code("export_exists",self.d.export,self.id,name="retained")

    def test_recovery_does_not_clean_a_live_or_untracked_operation(self):
        marker=self.d.disk.stage/"preserve-note";marker.write_text("keep")
        with self.d.disk.writer():self.code("busy",Desk(self.root).recover)
        self.assertEqual(self.d.recover(),[])
        self.assertTrue(marker.exists())
