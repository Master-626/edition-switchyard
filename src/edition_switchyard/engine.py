"""Local proofs for named documentation switch links across two static releases.

No crawl, user script execution, HTTP fetch, CDN inference or build step. The
release contract supplies navigation intent independently of either HTML archive.
"""
from copy import deepcopy
from hashlib import sha256
from html import escape
import json
import re
from urllib.parse import urlsplit

from ._html import RouteError
from ._site import Navigation, Site, member_key, printed, resolve, to_member


PROTOCOL="edition-switchyard/1"
PASS={"exact","permitted_fallback"}
_REPAIR={"wrong_language","wrong_edition","wrong_topic","wrong_page","wrong_fragment",
         "missing_fragment","ambiguous_fragment","broken_target","unknown_page","landing_identity",
         "redirect_loop","redirect_limit"}
_REASONS={
    "exact":"The named link reaches its contracted page and fragment.",
    "permitted_fallback":"The intended member is absent and the contract permits this edition and language homepage.",
    "source_missing":"The published source page is absent.",
    "source_identity":"The source page language or document marker disagrees with its manifest identity.",
    "source_redirect":"The source redirects before its named control can be used.",
    "missing_switcher":"No active anchor with this ID exists on the source page.",
    "ambiguous_switcher":"The switcher identity or navigation attributes are not unique.",
    "hidden_switcher":"The named switcher is explicitly hidden or inert.",
    "missing_alternate":"No matching alternate-language link exists in the document head.",
    "ambiguous_alternate":"More than one alternate or duplicate relevant attributes matched.",
    "missing_href":"The named control does not have an href value.",
    "unsupported_navigation":"Navigation depends on an unsupported URL, browsing context, script or redirect.",
    "outside_mount":"The link leaves the contract's origin or published mount.",
    "broken_target":"The destination is not available as an ordinary local HTML member.",
    "unknown_page":"The landed HTML file has no identity in the release contract.",
    "landing_identity":"The destination language or document marker disagrees with its manifest identity.",
    "wrong_language":"The reader lands in a different language.",
    "wrong_edition":"The reader lands in a different product edition.",
    "wrong_topic":"The reader lands on a different topic.",
    "wrong_page":"The landed page is not the required contract page.",
    "missing_fragment":"The link fragment has no target in the landed document.",
    "ambiguous_fragment":"The destination fragment matches more than one element.",
    "wrong_fragment":"The page is correct but the link does not take the reader to the required section.",
    "redirect_loop":"The local route repeats before reaching a document.",
    "redirect_limit":"The route exceeds eight local redirects.",
}


def _canon(x):
    return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()


def _digest(data):
    return sha256(data).hexdigest()


def _bad(msg):
    raise RouteError("invalid_contract",msg)


def _schema(x,required,optional=()):
    if not isinstance(x,dict) or not set(required)<=set(x)<=set(required)|set(optional):
        _bad("Missing or unknown contract field.")


def _text(s,limit=160):
    return isinstance(s,str) and 0<len(s)<=limit and s.isprintable() and s.strip()==s


def validate_contract(raw):
    _schema(raw,("mount","pages","journeys"),("alternates","origin"))
    try:
        if len(_canon(raw))>256<<10:_bad("Contract exceeds 256 KiB.")
    except (UnicodeError,TypeError,RecursionError,ValueError) as exc:
        if isinstance(exc,RouteError):raise
        _bad("Contract must be UTF-8 JSON.")
    mount=raw["mount"];origin=raw.get("origin","https://edition.invalid")
    if not _text(mount) or not re.fullmatch(r"/(?:[A-Za-z0-9._~-]+/)*",mount) or any(
            p in (".","..") for p in mount.split("/")):_bad("Use a canonical trailing-slash mount.")
    if not _text(origin) or not re.fullmatch(r"https?://[a-z0-9.-]+(?::[0-9]{1,5})?",origin):
        _bad("Origin must be an explicit HTTP(S) authority without paths or credentials.")
    if not isinstance(raw["pages"],list) or not 1<=len(raw["pages"])<=512:_bad("Specify 1–512 manifest pages.")
    pages={};members=set();urls=set()
    for p in raw["pages"]:
        _schema(p,("id","lang","edition","topic","url","member"))
        if not all(_text(p[k],512 if k in ("url","member") else 160) for k in p):
            _bad("Page fields must be nonempty printable strings.")
        if not re.fullmatch(r"[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*",p["lang"]):_bad("Invalid page language tag.")
        try:
            path,frag=resolve(mount,origin,mount,p["url"])
            if (frag or path!=p["url"] or not (path.endswith("/") or path.endswith(".html"))
                    or member_key(to_member(mount,path) or "/")!=p["member"]):
                _bad("Page URL and member must agree under the static directory-index profile.")
        except (RouteError,Navigation):
            _bad("Page URL/member must be canonical and inside the mount.")
        if p["id"] in pages or path in urls or p["member"].casefold() in members:_bad("Duplicate manifest identity.")
        pages[p["id"]]=p;urls.add(path);members.add(p["member"].casefold())
    alts=raw.get("alternates",[])
    if not isinstance(raw["journeys"],list) or not isinstance(alts,list) or not 1<=len(raw["journeys"])+len(alts)<=2048:
        _bad("Specify 1–2,048 total journeys and alternates.")
    check_ids=set();subjects=set()
    for kind,rows in (("journey",raw["journeys"]),("alternate",alts)):
        for row in rows:
            key="anchor_id" if kind=="journey" else "lang"
            _schema(row,("id","from","to",key),("fragment","fallback") if kind=="journey" else ())
            if not all(_text(row[k]) for k in ("id","from","to",key)) or not all(row[k] in pages for k in ("from","to")):
                _bad("Check IDs, subjects and source/destination page references must be valid.")
            subject=(kind,row["from"],row[key] if kind=="journey" else row[key].lower())
            if row["id"] in check_ids or subject in subjects:_bad("Duplicate check ID or source control.")
            check_ids.add(row["id"]);subjects.add(subject)
            if "fragment" in row and not _text(row["fragment"],256):_bad("Fragment must be a nonempty decoded HTML ID.")
            if kind=="alternate" and row["lang"].lower()!=pages[row["to"]]["lang"].lower():
                _bad("Alternate hreflang must match the intended destination language.")
            if "fallback" in row:
                fb=row["fallback"];_schema(fb,("to","when"))
                if not _text(fb["to"]) or fb["to"] not in pages or fb["when"]!="target-member-absent":
                    _bad("Only a named homepage on target-member-absent is supported.")
                target,home=pages[row["to"]],pages[fb["to"]]
                if (target["id"]==home["id"] or home["topic"].lower() not in ("home","index")
                        or home["lang"].lower()!=target["lang"].lower() or home["edition"]!=target["edition"]):
                    _bad("Fallback must be a distinct homepage of the requested edition and language.")
    return deepcopy({**raw,"origin":origin,"alternates":alts})


def _side(code,href=None,chain=None,landed=None,fragment=None,evidence=None):
    return {"status":code,"ok":code in PASS,"reason":_REASONS[code],"href":href,
            "chain":[] if chain is None else chain,"landed_page":landed,"fragment":fragment,
            "identity_evidence":evidence,"repairable":False}


class _Checker:
    def __init__(self,site,c):
        self.site=site;self.mount=c["mount"];self.origin=c["origin"]
        self.pages={p["id"]:p for p in c["pages"]}
        self.page_at={p["member"]:p for p in c["pages"]}

    def _absolute(self,source,doc,href):
        if len(doc.bases)>1:raise Navigation("unsupported_navigation")
        if doc.bases:
            path,fragment=resolve(self.mount,self.origin,source,doc.bases[0])
            source=printed(path,fragment)
        return resolve(self.mount,self.origin,source,href)

    def destination(self,r):
        page=self.pages[r["to"]]
        if page["member"] not in self.site.files and "fallback" in r:
            return self.pages[r["fallback"]["to"]],"",True
        return page,r.get("fragment",""),False

    def follow(self,r,source,href):
        expected,required_frag,is_fallback=self.destination(r)
        chain=[];seen=set()
        try:
            path,fragment=self._absolute(source["url"],self.site.document(source["member"]),href)
            for step in range(9):
                url=printed(path,fragment)
                chain.append(url)
                if url in seen:return _side("redirect_loop",href,chain,fragment=fragment)
                seen.add(url)
                member=to_member(self.mount,path)
                if member not in self.site.files:
                    if not path.endswith("/") and to_member(self.mount,path+"/") in self.site.files:
                        path+="/";continue
                    return _side("broken_target",href,chain,fragment=fragment)
                if not member.endswith(".html"):return _side("broken_target",href,chain,fragment=fragment)
                doc=self.site.document(member)
                if doc.refresh:
                    if len(doc.refresh)!=1:raise Navigation("unsupported_navigation")
                    m=re.fullmatch(r"\s*0(?:\.0+)?\s*;\s*url\s*=\s*(.+?)\s*",doc.refresh[0],re.I|re.S)
                    if not m:raise Navigation("unsupported_navigation")
                    dest=m[1]
                    if len(dest)>=2 and dest[0]==dest[-1] and dest[0] in ('"',"'"):dest=dest[1:-1]
                    path,fragment=self._absolute(path,doc,dest)
                    continue
                actual=self.page_at.get(member)
                if not actual:return _side("unknown_page",href,chain,fragment=fragment)
                identity="path_lang_marker" if doc.markers else "path_lang"
                out=lambda code:_side(code,href,chain,actual["id"],fragment,identity)
                if not doc.identity(actual):return out("landing_identity")
                if actual["id"]!=expected["id"]:
                    if actual["lang"].lower()!=expected["lang"].lower():return out("wrong_language")
                    if actual["edition"]!=expected["edition"]:return out("wrong_edition")
                    if actual["topic"]!=expected["topic"]:return out("wrong_topic")
                    return out("wrong_page")
                anchor=doc.fragment(fragment)
                if anchor!="ok":return out(anchor)
                if fragment!=required_frag:return out("wrong_fragment")
                return out("permitted_fallback" if is_fallback else "exact")
            return _side("redirect_limit",href,chain,fragment=fragment)
        except Navigation as exc:
            return _side(exc.code,href,chain)

    def run(self,r,kind,make_edits=False):
        source=self.pages[r["from"]];member=source["member"]
        if member not in self.site.files:return _side("source_missing"),None
        doc=self.site.document(member)
        if doc.refresh:return _side("source_redirect"),None
        if not doc.identity(source):return _side("source_identity"),None
        if kind=="journey":
            subject=r["anchor_id"]; group=doc.ids.get(subject,[])
            if not group or len(group)==1 and group[0].tag!="a":return _side("missing_switcher"),None
            if len(group)!=1 or group[0].duplicates:return _side("ambiguous_switcher"),None
            elt=group[0]
            if elt.hidden:return _side("hidden_switcher",elt.attrs.get("href")),None
            if ("download" in elt.attrs or elt.interactive or len(doc.base_targets)>1 or
                    elt.attrs.get("target",(doc.base_targets or ["_self"])[0]).lower() not in ("","_self")):
                return _side("unsupported_navigation",elt.attrs.get("href")),None
        else:
            subject=r["lang"];group=doc.alts.get(subject.lower(),[])
            if not group:return _side("missing_alternate"),None
            if len(group)!=1 or group[0].duplicates:return _side("ambiguous_alternate"),None
            elt=group[0]
        href=elt.attrs.get("href")
        if href is None:return _side("missing_href",href),None
        outcome=self.follow(r,source,href)
        if not make_edits or outcome["status"] not in _REPAIR or not elt.href_span:
            return outcome,None
        desired,frag,_=self.destination(r)
        value=printed(desired["url"],frag)
        if href==value or not self.follow(r,source,value)["ok"]:return outcome,None
        outcome["repairable"]=True
        return outcome,({"id":r["id"],"member":member,"subject_id":subject,"attribute":"href",
                         "expected_old":href,"new":value,"member_sha256":self.site.sha[member]},elt.href_span)


def _audited(old_zip,new_zip,contract):
    c=validate_contract(contract);old,new=Site(old_zip),Site(new_zip)
    a,b=_Checker(old,c),_Checker(new,c)
    hashes={"old":_digest(old_zip),"new":_digest(new_zip),"contract":_digest(_canon(c))}
    audit_id=_digest(_canon([PROTOCOL,hashes]))
    checks,edits,plans=[],[],{}
    for kind,rows in (("journey",c["journeys"]),("alternate",c["alternates"])):
        for r in rows:
            left,_=a.run(r,kind)
            right,plan=b.run(r,kind,True)
            if plan:
                edit,span=plan;edits.append(edit);plans[r["id"]]=(edit,span)
            same=all(left[k]==right[k] for k in ("status","href","chain","landed_page","fragment","identity_evidence"))
            change=("regression" if left["ok"] and not right["ok"] else "fixed" if not left["ok"] and right["ok"]
                    else "unchanged" if same else "changed")
            checks.append({"id":r["id"],"kind":kind,"from":r["from"],"to":r["to"],
                           "subject_id":r.get("anchor_id",r.get("lang")),"fragment":r.get("fragment"),
                           "old":left,"new":right,"change":change})
    counts={"checks":len(checks),"old_pass":sum(r["old"]["ok"] for r in checks),
            "new_pass":sum(r["new"]["ok"] for r in checks),"regressions":sum(r["change"]=="regression" for r in checks),
            "fixes":sum(r["change"]=="fixed" for r in checks),"remaining":sum(not r["new"]["ok"] for r in checks),
            "repairable":len(edits)}
    return {"protocol":PROTOCOL,"audit_id":audit_id,"hashes":hashes,"contract":c,
            "checks":checks,"counts":counts,"edits":edits},new,plans


def audit(old_zip,new_zip,contract):
    """Compare the same named navigation obligations across two immutable builds."""
    return _audited(old_zip,new_zip,contract)[0]


def propose(report):
    """Preview limited deterministic corrections. Application never trusts this preview."""
    if not isinstance(report,dict) or report.get("protocol")!=PROTOCOL or not isinstance(report.get("edits"),list):
        raise RouteError("invalid_report","Expected an Edition Switchyard audit.")
    return deepcopy(report["edits"])


def apply_candidate(old_zip,new_zip,contract,decision):
    """Approve named href changes only; return (fresh ZIP bytes, receipt, re-audit)."""
    report,site,plans=_audited(old_zip,new_zip,contract)
    if not isinstance(decision,dict) or set(decision)!={"audit_id","selected_ids"}:
        raise RouteError("invalid_decision","Expected audit_id and selected_ids.")
    if decision["audit_id"]!=report["audit_id"]:
        raise RouteError("stale_audit","Build bytes or contract changed. Re-audit before applying.")
    ids=decision["selected_ids"]
    if (not isinstance(ids,list) or any(not isinstance(i,str) or i not in plans for i in ids) or
            len(set(ids))!=len(ids)):
        raise RouteError("invalid_decision","Choose only distinct, currently proposed repair IDs.")
    selected=set(ids);groups={}
    for identifier,(edit,span) in plans.items():
        if identifier in selected:groups.setdefault(edit["member"],[]).append((span,edit))
    updates={};repairs=[]
    for member,spans in groups.items():
        doc=site.document(member);parts=[];pos=0
        for (start,end),edit in sorted(spans,key=lambda p:p[0]):
            if start<pos:
                raise RouteError("ambiguous_edit","Proposed edits overlap.")
            parts.extend([doc.text[pos:start],escape(edit["new"],quote=True)])
            pos=end
        parts.append(doc.text[pos:])
        updates[member]="".join(parts).encode("utf-8")
        repairs.append({"member":member,"before_sha256":_digest(site.read(member)),
                        "after_sha256":_digest(updates[member]),"check_ids":[e["id"] for _,e in spans]})
    output=site.replaced(updates)
    verified=audit(old_zip,output,contract)
    for before,after in zip(report["checks"],verified["checks"],strict=True):
        if before["id"] in selected:
            if not after["new"]["ok"]:
                raise RouteError("verification_failed","An approved edit did not restore its declared journey.")
        elif any(before["new"][k]!=after["new"][k] for k in ("status","href","chain","landed_page","fragment")):
            raise RouteError("other_journey_changed","An unrelated named journey changed; no handoff was produced.")
    ids_ordered=[k for k in plans if k in selected]
    receipt={"protocol":PROTOCOL,"audit_id":report["audit_id"],"hashes":report["hashes"],
             "selected_ids":ids_ordered,"repairs":repairs,"output_sha256":_digest(output),
             "re_audit_id":verified["audit_id"],"before_remaining":report["counts"]["remaining"],
             "after_remaining":verified["counts"]["remaining"]}
    return output,receipt,verified
