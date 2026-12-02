"""A small, original static guide with deliberate version-switch mistakes. No site JS."""
from html import escape
from io import BytesIO
from pathlib import Path
import json
import zipfile

MOUNT="/manual/"
def page(pid,lang,edition,topic,slug):
    member=f"{lang}/{edition}/{slug+'/' if slug else ''}index.html"
    return {"id":pid,"lang":lang,"edition":edition,"topic":topic,"url":MOUNT+member[:-10],"member":member}

PAGES=[
    page("fr14.install","fr","1.4","install","installation"),
    page("en14.install","en","1.4","install","install"),
    page("fr20.install","fr","2.0","install","setup"),
    page("en20.install","en","2.0","install","setup"),
    page("fr14.auth","fr","1.4","auth","connexion"),
    page("fr20.auth","fr","2.0","auth","connexion"),
    page("fr20.home","fr","2.0","home",""),
    page("en20.home","en","2.0","home",""),
]
P={v["id"]:v for v in PAGES}
A="fr14.install"
JOURNEYS=[
    {"id":"switch-edition","from":A,"anchor_id":"switch-edition","to":"fr20.install","fragment":"linux"},
    {"id":"switch-language","from":A,"anchor_id":"switch-language","to":"en14.install","fragment":"packages"},
    {"id":"local-section","from":A,"anchor_id":"local-section","to":A,"fragment":"packages"},
    {"id":"return-to-lts","from":"en20.install","anchor_id":"return-to-lts","to":"en14.install","fragment":"linux"},
    {"id":"auth-home-fallback","from":"fr14.auth","anchor_id":"switch-auth","to":"fr20.auth","fallback":{"to":"fr20.home","when":"target-member-absent"}},
    {"id":"stable-home","from":"fr20.install","anchor_id":"release-home","to":"fr20.home"},
]
ALTERNATES=[{"id":"head-lts-en","from":A,"lang":"en","to":"en14.install"}]
CONTRACT={"mount":MOUNT,"pages":PAGES,"journeys":JOURNEYS,"alternates":ALTERNATES}
def contract_bytes():
    return (json.dumps(CONTRACT,ensure_ascii=False,indent=2)+"\n").encode()

def _item(i,url,text):
    return f'<a id="{i}" href="{url}">{text}</a>'
def bodies(role):
    if role not in {"old","new","corrected"}:raise ValueError("Unknown sample edition.")
    bad=role=="new"
    out={}
    for p in PAGES:
        pid=p["id"]
        if pid=="fr20.auth":continue # No translation in this edition; the contract allows its homepage.
        head=""
        links=[]
        if pid==A:
            head='<link rel="alternate" hreflang="en" href="'+P["en20.install" if bad else "en14.install"]["url"]+'">'
            links=[_item("switch-edition",P["en20.install" if bad else "fr20.install"]["url"]+"#linux","Guide 2.0"),
                   _item("switch-language",P["en14.install"]["url"]+("#binaries" if bad else "#packages"),"English, same edition"),
                   _item("local-section","#packages","Paquets")]
        if pid=="en20.install" and not bad:
            links=[_item("return-to-lts",P["en14.install"]["url"]+"#linux","Previous edition")]
        if pid=="fr14.auth":links=[_item("switch-auth",P["fr20.home"]["url"],"Accueil 2.0")]
        if pid=="fr20.install":links=[_item("release-home",P["fr20.home"]["url"],"Accueil")]
        text="<h1>"+escape(p["topic"].title())+" — "+p["edition"]+"</h1>"
        if p["topic"]=="install":
            text+='<h2 id="linux">Linux</h2><p>Install the harbor handbook on a workstation.</p><h2 id="packages">Packages</h2>'
        else:text+="<p>Handbook for the harbor relay team.</p>"
        doc=f'<!doctype html>\n<html lang="{p["lang"]}"><head><meta charset="utf-8"><title>Harbor / {pid}</title>{head}</head><body><nav>{" | ".join(links)}</nav><main data-doc-id="{pid}">{text}</main></body></html>\n'
        out[p["member"]]=doc.encode()
    out["assets/chart.txt"]=b"Reference chart\r\nDo not reformat this file.\r\n"
    out["release.txt"]=role.encode()
    return out
def archive(role):
    buf=BytesIO()
    with zipfile.ZipFile(buf,"w") as z:
        for name,raw in sorted(bodies(role).items()):
            info=zipfile.ZipInfo(name,(2025,1,1,0,0,0));info.external_attr=0o100644<<16
            z.writestr(info,raw,compress_type=zipfile.ZIP_DEFLATED)
    return buf.getvalue()
def write_demo(destination):
    p=Path(destination);p.mkdir(parents=True,exist_ok=False)
    for role in ("old","new","corrected"):(p/(role+".zip")).write_bytes(archive(role))
    (p/"contract.json").write_bytes(contract_bytes())
