"""Independent reader probe over the original demo build, its repair, and the full correction.

The server only exposes locally generated demo HTML, with scripts and all external
resources disabled. It does not take a ZIP or URL from the caller.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import unquote,urljoin,urlsplit
from urllib.request import urlopen
from zipfile import ZipFile
from edition_switchyard.engine import audit,propose,apply_candidate
from edition_switchyard.fixtures import archive,CONTRACT

# Independent expectations, not reconstructed from the engine's report/contract.
A="/manual/fr/1.4/installation/"
B="/manual/en/2.0/setup/"
C="/manual/fr/1.4/connexion/"
CASES=[
    (A,"switch-edition"),(A,"switch-language"),(A,"local-section"),(B,"return-to-lts"),
    (C,"switch-auth"),("/manual/fr/2.0/setup/","release-home"),(A,"@en"),
]
GOOD=[
    ("fr20.install","linux",True),("en14.install","packages",True),("fr14.install","packages",True),
    ("en14.install","linux",True),("fr20.home","",True),("fr20.home","",True),("en14.install","",True)]
BAD=[("en20.install","linux",True),("en14.install","binaries",False),GOOD[2],(None,"",False),GOOD[4],GOOD[5],("en20.install","",True)]

class Document(HTMLParser):
    def __init__(self,data):
        super().__init__();self.links={};self.sections=set();self.page=None;self.feed(data.decode("utf-8"))
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="a" and "id" in a:self.links[a["id"]]=a.get("href")
        if tag=="link" and a.get("rel")=="alternate":self.links["@"+a["hreflang"]]=a.get("href")
        if "id" in a:self.sections.add(a["id"])
        if tag=="main":self.page=a.get("data-doc-id")

def files(blob):
    with ZipFile(io.BytesIO(blob)) as z:return {k:z.read(k) for k in z.namelist()}

def run(browser=False):
    old,new=archive("old"),archive("new")
    report=audit(old,new,CONTRACT)
    ids=[i["id"] for i in propose(report)]
    assert set(ids)=={"switch-edition","switch-language","head-lts-en"},ids
    fixed,receipt,second=apply_candidate(old,new,CONTRACT,{"audit_id":report["audit_id"],"selected_ids":ids})
    assert {row["id"] for row in second["checks"] if not row["new"]["ok"]}=={"return-to-lts"}
    inputs={"old":files(old),"candidate":files(new),"replay":files(fixed),"corrected":files(archive("corrected"))}
    untouched=inputs["candidate"].keys()-{"fr/1.4/installation/index.html"}
    assert inputs["candidate"].keys()==inputs["replay"].keys()
    assert all(inputs["candidate"][k]==inputs["replay"][k] for k in untouched)
    class Serve(BaseHTTPRequestHandler):
        def log_message(self,*_): pass
        def do_GET(self):
            # Each evidence build gets its own origin/port so absolute site paths behave normally.
            u=urlsplit(self.path)
            member=unquote(u.path.removeprefix("/manual/"))
            if not member or member.endswith("/"):member+="index.html"
            if not u.path.startswith("/manual/") or member not in self.server.contents:
                self.send_error(404);return
            raw=self.server.contents[member]
            self.send_response(200);self.send_header("Content-Type","text/html; charset=utf-8")
            self.send_header("Content-Security-Policy","default-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
            self.send_header("Content-Length",str(len(raw)));self.end_headers();self.wfile.write(raw)
    witnessed=0;servers=[];origins={};observed={}
    try:
        for label,content in inputs.items():
            srv=ThreadingHTTPServer(("127.0.0.1",0),Serve);srv.contents=content;servers.append(srv)
            threading.Thread(target=srv.serve_forever,daemon=True).start()
            base="http://127.0.0.1:"+str(srv.server_port);origins[label]=base;rows=[]
            for source,subject in CASES:
                with urlopen(base+source,timeout=5) as res:doc=Document(res.read())
                h=doc.links.get(subject)
                if not h:rows.append((None,"",False));continue
                loc=urlsplit(urljoin(base+source,h));assert loc.netloc==urlsplit(base).netloc
                with urlopen(base+loc.path,timeout=5) as res:
                    assert res.status==200
                    land=Document(res.read())
                rows.append((land.page,loc.fragment,not loc.fragment or loc.fragment in land.sections))
            expected=BAD if label=="candidate" else [*GOOD[:3],BAD[3],*GOOD[4:]] if label=="replay" else GOOD
            assert rows==expected,(label,rows);witnessed+=len(rows);observed[label]=rows
        if browser:
            with tempfile.TemporaryDirectory() as t:
                f=Path(t)/"spec.json";f.write_text(json.dumps({"origins":origins,"cases":CASES,"expected":observed}),encoding="utf-8")
                subprocess.run(["node",str(Path(__file__).resolve().parents[1]/"scripts"/"reader.cjs"),str(f)],check=True,timeout=90)
        return {"reader_observations":witnessed,"builds":list(inputs),"regressions":report["counts"]["regressions"],
                "selected_repairs":ids,"unresolved_after_repair":["return-to-lts"],"unchanged_members_checked":len(untouched),
                "candidate_zip_sha256":hashlib.sha256(new).hexdigest(),"repaired_zip_sha256":hashlib.sha256(fixed).hexdigest(),
                "chromium_reader_checked":browser}
    finally:
        for s in servers:s.shutdown();s.server_close()
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--browser",action="store_true");a=p.parse_args()
    print(json.dumps(run(a.browser),indent=2))
