"""Inspect a built guide, stage route repairs, and verify a new archive independently."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
from . import __version__

def read(p,cap):
    with p.open("rb") as f:data=f.read(cap+1)
    if len(data)>cap:raise ValueError("Input exceeds the supported size.")
    return data

def main(argv=None):
    p=argparse.ArgumentParser(prog="edition-switchyard",description=__doc__)
    p.add_argument("-w","--workspace",type=Path,default=Path("switchyard-data"))
    p.add_argument("--version",action="version",version=__version__)
    sub=p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("demo",help="Create the Harbor Handbook sample review.")
    a=sub.add_parser("fixtures",help="Write old, candidate and corrected ZIPs and a contract to a NEW folder.");a.add_argument("directory",type=Path)
    a=sub.add_parser("compare",help="Open a review of two built static sites.")
    for n in ["old","new","contract"]:a.add_argument(n,type=Path)
    a=sub.add_parser("routes",help="Inspect outcomes, proposed repairs, revision and review history.")
    a.add_argument("--audit-id");a.add_argument("--only",choices=["failed","repairable","all"],default="all")
    a=sub.add_parser("select",help="Replace the selection with these repairable route IDs (empty clears the selection).")
    a.add_argument("audit_id");a.add_argument("route_id",nargs="*");a.add_argument("--revision",type=int)
    a=sub.add_parser("export",help="Write a new named ZIP/report pair and replay every obligation.")
    a.add_argument("audit_id");a.add_argument("name");a.add_argument("--revision",type=int)
    a=sub.add_parser("save",help="Verify both exported siblings and copy one to a NEW destination.")
    a.add_argument("audit_id");a.add_argument("name");a.add_argument("kind",choices=["zip","report"]);a.add_argument("destination",type=Path)
    a=sub.add_parser("verify-patch",help="Detached replay. An authentic patch can still have unresolved routes.")
    for n in ["old","new","contract","patched","report"]:a.add_argument(n,type=Path)
    a.add_argument("--require-pass",action="store_true",help="Exit 3 if the authentic patch still has unresolved routes.")
    a=sub.add_parser("gate",help="Exit 3 if the chosen audit still fails; importing the patched ZIP is a separate audit.");a.add_argument("--audit-id")
    a=sub.add_parser("activate");a.add_argument("audit_id")
    sub.add_parser("recover",help="Recover abandoned local transaction staging; preserve published exports.")
    a=sub.add_parser("serve");a.add_argument("--port",type=int,default=8769)
    v=p.parse_args(argv);rc=0
    from .fixtures import archive,contract_bytes,write_demo
    from .store import Desk,verify_export,MAX_ZIP,MAX_REPORT,MAX_CONTRACT
    try:
        if v.cmd=="serve":
            from .web import serve
            if not 1<=v.port<=65535:raise ValueError("Invalid port.")
            serve(v.workspace,host="127.0.0.1",port=v.port);return 0
        if v.cmd=="fixtures":write_demo(v.directory);out={"directory":str(v.directory)}
        elif v.cmd=="verify-patch":
            rep=verify_export(read(v.old,MAX_ZIP),read(v.new,MAX_ZIP),read(v.contract,MAX_CONTRACT),read(v.patched,MAX_ZIP),read(v.report,MAX_REPORT))
            out={"valid":True,"replay_audit_id":rep["audit_id"],"counts":rep["counts"]}
            if v.require_pass and rep["counts"]["remaining"]:rc=3
        else:
            desk=Desk(v.workspace)
            if v.cmd in ("demo","compare","activate"):
                if v.cmd=="demo":st=desk.create(archive("old"),archive("new"),contract_bytes())
                elif v.cmd=="compare":st=desk.create(read(v.old,MAX_ZIP),read(v.new,MAX_ZIP),read(v.contract,MAX_CONTRACT))
                else:st=desk.activate(v.audit_id)
                out={"audit_id":st["audit_id"],"counts":st["report"]["counts"],"revision":st["revision"]}
            elif v.cmd in ("routes","gate"):
                st=desk.state(v.audit_id)
                if not st["initialized"]:raise ValueError("Run compare or demo first.")
                rep=st["report"];out={"audit_id":st["audit_id"],"counts":rep["counts"],"revision":st["revision"]}
                if v.cmd=="gate":rc=3 if rep["counts"]["remaining"] else 0
                else:
                    can={e["id"] for e in rep["edits"]}
                    out.update(checks=[x for x in rep["checks"] if v.only=="all" or v.only=="failed" and not x["new"]["ok"] or v.only=="repairable" and x["id"] in can],
                               selected=st["selected"],exports=st["exports"],sessions=st["sessions"],proposals=rep["edits"])
            elif v.cmd=="select":
                st=desk.select(v.audit_id,v.route_id,if_revision=v.revision);out={"audit_id":st["audit_id"],"selected":st["selected"],"revision":st["revision"]}
            elif v.cmd=="export":out=desk.export(v.audit_id,name=v.name,if_revision=v.revision)
            elif v.cmd=="save":
                content=desk.file(v.audit_id,v.name,v.kind)
                with v.destination.open("xb") as f:f.write(content)
                out={"file":str(v.destination),"bytes":len(content),"sha256":hashlib.sha256(content).hexdigest()}
            else:out=desk.recover()
        print(json.dumps(out,ensure_ascii=True,indent=2));return rc
    except KeyboardInterrupt:return 130
    except (ValueError,KeyError,TypeError,OSError) as err:
        print(json.dumps(err.to_dict() if hasattr(err,"to_dict") else {"error":type(err).__name__,"message":str(err) if isinstance(err,ValueError) else "Check local inputs, destination and access."},ensure_ascii=True),file=sys.stderr);return 2
