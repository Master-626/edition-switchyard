"""Real TCP upload, reader checks, selected re-publication, download and re-import."""
import base64
import hashlib
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest

from edition_switchyard.fixtures import archive,contract_bytes
from edition_switchyard.web import make_server


class WebTests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup)
        self.root=Path(self.t.name)/"Desk with spaces";self.s=make_server(self.root,port=0)
        t=threading.Thread(target=self.s.serve_forever,kwargs={"poll_interval":.02},daemon=True);t.start()
        self.addCleanup(t.join,4);self.addCleanup(self.s.server_close);self.addCleanup(self.s.shutdown)
        self.origin=f"http://127.0.0.1:{self.s.server_port}"
        self.token=json.loads(self.req("GET","/api/state")[2])["token"]

    def req(self,method,path,b=None,h=None):
        c=http.client.HTTPConnection("127.0.0.1",self.s.server_port,timeout=8)
        try:
            c.request(method,path,body=b,headers=h or {});r=c.getresponse()
            return r.status,dict(r.getheaders()),r.read()
        finally:c.close()

    def h(self):return {"Origin":self.origin,"X-Proof-Token":self.token,"Content-Type":"application/json"}
    def post(self,k,d):return self.req("POST","/api/"+k,json.dumps(d),self.h())
    def ok(self,k,d):
        status,_,b=self.post(k,d);self.assertEqual(status,200,b);return json.loads(b)
    def uploads(self,data=None):
        return {k:base64.b64encode(v).decode("ascii") for k,v in
                (("old",archive("old")),("new",archive("new") if data is None else data),("contract",contract_bytes()))}

    def test_browser_scope_and_early_refusal(self):
        with self.assertRaises(ValueError):make_server(self.root/"else","0.0.0.0",0)
        for path in ("/","/press.css","/press.js","/folio.svg"):
            s,h,b=self.req("GET",path);self.assertEqual(s,200);self.assertTrue(b)
            self.assertIn("frame-ancestors 'none'",h["Content-Security-Policy"])
            self.assertEqual(h["Cache-Control"],"no-store")
        self.assertEqual(self.req("GET","/release.zip")[0],404)
        self.assertEqual(self.req("GET","/api/state",h={"Host":"unrelated.invalid"})[0],403)
        self.assertEqual(self.req("GET","/api/state",h={"Origin":"https://unrelated.invalid"})[0],403)
        self.assertEqual(self.req("POST","/api/recover","{}",{**self.h(),"X-Proof-Token":"not-current"})[0],403)
        self.assertEqual(self.req("POST","/api/recover","{}",{**self.h(),"Content-Type":"text/plain"})[0],415)
        self.assertEqual(self.req("POST","/api/recover","x"*270000,self.h())[0],413)

    def test_invalid_upload_keeps_workspace_empty(self):
        self.assertEqual(self.post("create",self.uploads(b"not a zip"))[0],422)
        self.assertFalse(json.loads(self.req("GET","/api/state")[2])["initialized"])
        d=self.uploads();d["contract"]="!!";self.assertEqual(self.post("create",d)[0],400)
        self.assertEqual(list((self.root/"audits").iterdir()),[])

    def test_partial_patch_persist_download_and_reaudit_actual_zip(self):
        s=self.ok("create",self.uploads());a=s["audit_id"]
        self.assertEqual(s["report"]["counts"]["remaining"],4)
        selection={"audit_id":a,"ids":["switch-language"],"revision":0}
        st=self.ok("select",selection)
        self.assertEqual(st["selected"],["switch-language"])
        self.assertEqual(self.post("select",selection)[0],409)
        self.assertEqual(json.loads(self.req("GET","/api/state")[2])["selected"],st["selected"])
        plan={"audit_id":a,"name":"french-proof","revision":1}
        m=self.ok("export",plan)
        self.assertEqual(m["remaining"],3);self.assertEqual(self.post("export",plan)[0],409)
        args={"audit_id":a,"name":m["name"]}
        code,h,data=self.post("download",{**args,"kind":"zip"});self.assertEqual(code,200)
        self.assertEqual(h["Content-Disposition"],'attachment; filename="candidate.zip"')
        self.assertEqual(hashlib.sha256(data).hexdigest(),m["hashes"]["candidate.zip"])
        code,h,b=self.post("download",{**args,"kind":"report"});self.assertEqual(code,200)
        self.assertEqual(h["Content-Disposition"],'attachment; filename="report.json"')
        self.assertEqual(json.loads(b)["reaudit"]["counts"]["remaining"],3)
        again=self.ok("create",self.uploads(data));self.assertEqual(again["report"]["counts"]["remaining"],3)
        self.assertEqual(again["selected"],[]);self.assertNotEqual(again["audit_id"],a)
        self.assertEqual(self.ok("create",self.uploads(archive("corrected")))["report"]["counts"]["remaining"],0)
        self.assertEqual(self.ok("activate",{"audit_id":a})["selected"],["switch-language"])
        (self.root/m["zip"]).write_bytes(b"changed")
        self.assertEqual(self.post("download",{**args,"kind":"report"})[0],422)
