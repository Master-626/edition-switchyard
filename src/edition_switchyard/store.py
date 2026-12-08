"""Keep source archives immutable and publish selected, re-audited editions atomically."""
from __future__ import annotations

from datetime import datetime,timezone
import hashlib
import os
import re

from .engine import audit, apply_candidate
from ._disk import StoreError as StoreError
from ._disk import Transactions,fail,json_bytes,obj,plain,put,read,sync

MAX_ZIP=32*1024*1024
MAX_CONTRACT=256*1024
MAX_REPORT=96*1024*1024
_PROTO="edition-switchyard/export-v1"
_ID=re.compile("[0-9a-f]{64}")


def sha(data): return hashlib.sha256(data).hexdigest()


def _sources(old,new,contract):
    if any(type(x) is not bytes or not 0<len(x)<=MAX_ZIP for x in (old,new)):
        fail("archive_limit","Choose nonempty ZIP archives of at most 32 MiB.")
    raw=json_bytes(contract) if isinstance(contract,dict) else contract
    if type(raw) is not bytes or not 0<len(raw)<=MAX_CONTRACT:
        fail("contract_limit","Choose a UTF-8 JSON contract of up to 256 KiB.")
    spec=obj(raw)
    h={"old":sha(old),"new":sha(new),"contract":sha(raw)}
    return raw,spec,h,sha(json_bytes(["edition-switchyard/input-v1",h]))


def _name(name):
    if (not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}",name)
            or name.upper() in {"CON","PRN","AUX","NUL",*(f"{a}{n}" for a in ("LPT","COM") for n in range(1,10))}):
        fail("invalid_name","Choose a short edition name using letters, digits, hyphens or underscores.")
    return name


def _key(v):
    if not isinstance(v,str) or not _ID.fullmatch(v):fail("invalid_id","Choose an existing audit.")
    return v


def _selected(report,ids):
    if (not isinstance(ids,list) or any(not isinstance(x,str) for x in ids)
            or len(set(ids))!=len(ids) or set(ids)-{x["id"] for x in report["edits"]}):
        fail("invalid_selection","Only unique, proposed href edits may be selected.")
    return sorted(ids)


def _doc(aid,r,h,rev,ids,receipt,again):
    return {"protocol":_PROTO,"workspace_audit_id":aid,"engine_audit_id":r["audit_id"],"input_hashes":h,
            "revision":rev,"selected":ids,"receipt":receipt,"reaudit":again}


def _verify_loaded(old,new,spec,h,aid,r,out,data):
    doc=obj(data)
    ids=_selected(r,doc.get("selected"));revision=doc.get("revision")
    if type(revision) is not int or revision<0:
        fail("invalid_report","Invalid plan revision in handoff evidence.")
    # Reapply the exact selected plan and independently audit the ACTUAL output.
    # Never trust the recorded green/red counts or any source path in a manifest.
    replay,receipt,_=apply_candidate(old,new,spec,{"audit_id":r["audit_id"],"selected_ids":ids})
    if sha(out)!=sha(replay):fail("candidate_mismatch","Candidate bytes differ from a replay of the reviewed plan.")
    again=audit(old,out,spec)
    if json_bytes(doc)!=json_bytes(_doc(aid,r,h,revision,ids,receipt,again)):
        fail("report_mismatch","The exported report differs from a fresh verification.")
    return again


def verify_export(old,new,contract,candidate,report):
    """Detached verification against the supplied, trusted originals; not a signature."""
    if type(candidate) is not bytes or not 0<len(candidate)<=MAX_ZIP or type(report) is not bytes or not 0<len(report)<=MAX_REPORT:
        fail("artifact_size","Invalid candidate or report size.")
    _,spec,h,aid=_sources(old,new,contract)
    return _verify_loaded(old,new,spec,h,aid,audit(old,new,spec),candidate,report)


class Desk:
    def __init__(self,workspace):
        self.disk=Transactions(workspace)
        self.root=self.disk.root;self.audits=self.root/"audits"
        self.audits.mkdir(mode=0o700,exist_ok=True);plain(self.audits,True)

    def recover(self):return self.disk.recover()

    def _dir(self,aid):return plain(plain(self.audits,True)/_key(aid),True)

    def _sessions(self):
        ms=[]
        for p in plain(self.audits,True).iterdir():
            if _ID.fullmatch(p.name):
                m=obj(read(plain(p,True)/"inputs.json",8192))
                if m.get("audit_id")!=p.name:fail("damaged_session","Stored audit identity does not match its directory.")
                ms.append(m)
        return sorted(ms,key=lambda m:(m["created_at"],m["audit_id"]),reverse=True)

    def _activate(self,tx,aid):
        dest=self.root/"active.json"
        if os.path.lexists(dest):plain(dest)
        put(tx/"next-active",json_bytes({"audit_id":aid}));os.replace(tx/"next-active",dest);sync(self.root)

    def create(self,old,new,contract):
        raw,spec,h,aid=_sources(old,new,contract)
        with self.disk.transaction() as tx:
            dest=plain(self.audits,True)/aid
            if not os.path.lexists(dest):
                r=audit(old,new,spec)
                stage=tx/"audit";stage.mkdir();(stage/"exports").mkdir()
                for name,data in (("baseline.zip",old),("release.zip",new),("contract.json",raw)):
                    put(stage/name,data)
                put(stage/"inputs.json",json_bytes({"audit_id":aid,"engine_audit_id":r["audit_id"],"hashes":h,
                    "created_at":datetime.now(timezone.utc).isoformat(timespec="milliseconds")}))
                put(stage/"plan.json",json_bytes({"audit_id":aid,"engine_audit_id":r["audit_id"],"revision":0,"selected":[]}))
                sync(stage);stage.rename(dest);sync(self.audits)
            loaded=self._load(aid);self._activate(tx,aid)
            return self._state(aid,loaded)

    def _load(self,aid):
        p=self._dir(aid);m=obj(read(p/"inputs.json",8192))
        old,new=(read(p/name,MAX_ZIP) for name in ("baseline.zip","release.zip"))
        _,spec,h,bound=_sources(old,new,read(p/"contract.json",MAX_CONTRACT))
        if m.get("hashes")!=h or m.get("audit_id")!=aid or bound!=aid:
            fail("stale_inputs","The stored inputs changed. Restore the reviewed bytes or start a new audit.")
        r=audit(old,new,spec);plan=obj(read(p/"plan.json",4*1024*1024))
        if (m.get("engine_audit_id")!=r["audit_id"] or plan.get("audit_id")!=aid or
                plan.get("engine_audit_id")!=r["audit_id"] or type(plan.get("revision")) is not int or plan["revision"]<0):
            fail("stale_plan","The stored plan does not describe this audit.")
        plan["selected"]=_selected(r,plan.get("selected"))
        return p,old,new,spec,h,r,plan

    def _exports(self,p):
        records=[]
        for d in plain(p/"exports",True).iterdir():
            if d.is_dir() and os.path.lexists(d/"artifact.json"):
                m=obj(read(plain(d,True)/"artifact.json",MAX_REPORT))
                if m.get("name")!=_name(d.name):fail("damaged_export","Invalid edition metadata.")
                records.append(m)
        return sorted(records,key=lambda x:(x["revision"],x["name"]),reverse=True)

    def _state(self,aid,loaded):
        p,_,_,_,_,r,plan=loaded
        return {"initialized":True,"audit_id":aid,"report":r,"selected":plan["selected"],"revision":plan["revision"],
                "exports":self._exports(p),"sessions":self._sessions()}

    def state(self,audit_id=None):
        if audit_id is None:
            ms=self._sessions()
            if not ms:return {"initialized":False,"audit_id":None,"report":None,"selected":[],"revision":0,"exports":[],"sessions":[]}
            f=self.root/"active.json"
            audit_id=obj(read(f,8192)).get("audit_id") if os.path.lexists(f) else ms[0]["audit_id"]
        return self._state(audit_id,self._load(audit_id))

    def activate(self,audit_id):
        with self.disk.transaction() as tx:
            loaded=self._load(audit_id);self._activate(tx,audit_id)
            return self._state(audit_id,loaded)

    @staticmethod
    def _revision(plan,expected):
        if expected is not None and (type(expected) is not int or expected!=plan["revision"]):
            fail("stale_revision","Another tab or process has changed the plan. Reload before saving.")

    def select(self,audit_id,ids,*,if_revision=None):
        with self.disk.transaction() as tx:
            loaded=self._load(audit_id);p,_,_,_,_,r,plan=loaded
            self._revision(plan,if_revision);v=_selected(r,ids)
            if v!=plan["selected"]:
                plan.update(selected=v,revision=plan["revision"]+1)
                put(tx/"next-plan",json_bytes(plan));os.replace(tx/"next-plan",p/"plan.json");sync(p)
            return self._state(audit_id,loaded)

    def export(self,audit_id,*,name="revision",if_revision=None):
        name=_name(name)
        with self.disk.transaction() as tx:
            p,old,new,spec,h,r,plan=self._load(audit_id);self._revision(plan,if_revision)
            ex=plain(p/"exports",True)
            if any(d.name.casefold()==name.casefold() for d in ex.iterdir()):
                fail("export_exists","This edition name already exists. Choose a new name; nothing was overwritten.")
            ids=plan["selected"]
            out,receipt,again=apply_candidate(old,new,spec,{"audit_id":r["audit_id"],"selected_ids":ids})
            report=json_bytes(_doc(audit_id,r,h,plan["revision"],ids,receipt,again))
            if len(report)>MAX_REPORT or len(out)>MAX_ZIP:fail("artifact_size","Candidate or report exceeds the handoff size limit.")
            left=[{"id":c["id"],"status":c["new"]["status"],"reason":c["new"]["reason"]} for c in again["checks"] if not c["new"]["ok"]]
            path=f"audits/{audit_id}/exports/{name}"
            meta={"name":name,"audit_id":audit_id,"engine_audit_id":r["audit_id"],"revision":plan["revision"],"selected":ids,
                  "before_remaining":r["counts"]["remaining"],"remaining":len(left),"remaining_checks":left,
                  "status":"needs_work" if left else "pass","reaudit_id":again["audit_id"],
                  "zip":path+"/candidate.zip","report":path+"/report.json",
                  "hashes":{"candidate.zip":sha(out),"report.json":sha(report)}}
            stage=tx/"edition";stage.mkdir();put(stage/"candidate.zip",out);put(stage/"report.json",report)
            put(stage/"artifact.json",json_bytes(meta));sync(stage);stage.rename(ex/name);sync(ex)
            return meta

    def file(self,audit_id,name,kind):
        name=_name(name)
        if kind not in ("zip","report"):fail("invalid_artifact","Choose the candidate ZIP or the recheck report.")
        p,old,new,spec,h,r,_=self._load(audit_id)
        d=plain(plain(p/"exports",True)/name,True);meta=obj(read(d/"artifact.json",MAX_REPORT))
        out=read(d/"candidate.zip",MAX_ZIP);doc=read(d/"report.json",MAX_REPORT)
        if (meta.get("audit_id")!=audit_id or meta.get("name")!=name or
                meta.get("hashes")!={"candidate.zip":sha(out),"report.json":sha(doc)}):
            fail("damaged_export","One or both handoff artifacts differ from their recorded hashes.")
        again=_verify_loaded(old,new,spec,h,audit_id,r,out,doc)
        if meta.get("remaining")!=again["counts"]["remaining"] or meta.get("reaudit_id")!=again["audit_id"]:
            fail("report_mismatch","The saved recheck result is inconsistent.")
        return out if kind=="zip" else doc
