"""Non-executing index of a bounded static navigation subset.

HTMLParser records source spans; it is not a rendering engine. Visibility here
means no explicit static hiding attribute or simple inline hiding declaration.
"""
from dataclasses import dataclass
from html import unescape
from html.parser import HTMLParser
import re


class RouteError(ValueError):
    def __init__(self,code,message,**details):
        self.code, self.details = code,details
        super().__init__(message)
    def to_dict(self):
        return {"code":self.code,"message":str(self),**self.details}


_VOID=set("area base br col embed hr img input link meta param source track wbr".split())
_RAW=re.compile(r"([^\s=/>]+)(?:\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+)))?",re.S)


@dataclass
class Element:
    tag:str
    attrs:dict
    duplicates:set
    hidden:bool
    interactive:bool
    href_span:tuple|None


class Document(HTMLParser):
    def __init__(self,raw):
        super().__init__(convert_charrefs=True)
        try:
            self.text=raw.decode("utf-8")
        except UnicodeDecodeError:
            raise RouteError("invalid_html","Tracked HTML must be UTF-8.") from None
        if "\0" in self.text:
            raise RouteError("invalid_html","NUL in HTML is unsupported.")
        self.lines=[0,*[m.end() for m in re.finditer("\n",self.text)]]
        self.stack=[]; self.ids={};self.names={};self.alts={};self.langs=[];self.markers=[]
        self.bases=[];self.base_targets=[];self.refresh=[];self.nodes=0
        try:
            self.feed(self.text);self.close()
        except (AssertionError,ValueError) as exc:
            if isinstance(exc,RouteError):raise
            raise RouteError("invalid_html","Cannot parse the tracked HTML document.") from None

    def handle_starttag(self,tag,attrs):
        row,col=self.getpos()
        start=self.lines[row-1]+col
        self.nodes+=1
        if self.nodes>50000 or len(self.stack)>256:
            raise RouteError("html_limit","HTML node count or nesting exceeds the supported profile.")
        raw=self.get_starttag_text()
        a={};dupes=set()
        for key,value in attrs:
            if key in a:dupes.add(key)
            else:a[key]="" if value is None else value
        parent=self.stack[-1] if self.stack else None
        hidden=(bool(parent and parent[1]) or "hidden" in a or "inert" in a or
                a.get("aria-hidden","").lower()=="true" or tag in ("template","noscript") or bool(re.search(
                    r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse))\s*(?:!important\s*)?(?:;|$)",
                    a.get("style",""),re.I)))
        active=(bool(parent and parent[2]) or any(k.startswith("on") for k in a)
                or a.get("aria-disabled","").lower()=="true")
        in_head=tag=="head" or bool(parent and parent[3])
        # Inert template/noscript contents are not part of the active graph.
        inert_tree=tag in ("template","noscript") or bool(parent and parent[4])
        href_span=None
        if "href" in a and "href" not in dupes:
            first=re.match(r"<\s*[^\s/>]+",raw)
            pos=first.end() if first else 0
            for m in _RAW.finditer(raw,pos):
                if m[1].lower()=="href":
                    group=2 if m[2] is not None else 3 if m[3] is not None else None
                    if group and unescape(m[group])==a["href"]:
                        href_span=(start+m.start(group),start+m.end(group))
                    break
        item=Element(tag,a,dupes,hidden,active,href_span)
        if not inert_tree:
            if "id" in a:self.ids.setdefault(a["id"],[]).append(item)
            if tag=="a" and "name" in a:self.names.setdefault(a["name"],[]).append(item)
            if tag=="html":self.langs.append(a.get("lang","") if "lang" not in dupes else "")
            if tag=="main" and "data-doc-id" in a:
                self.markers.append(a["data-doc-id"] if "data-doc-id" not in dupes else "")
            if tag=="link" and in_head and "alternate" in a.get("rel","").lower().split() and "hreflang" in a:
                self.alts.setdefault(a["hreflang"].lower(),[]).append(item)
            if tag=="base" and in_head:
                if "href" in a:self.bases.append(a["href"])
                if "target" in a:self.base_targets.append(a["target"])
            if tag=="meta" and in_head and a.get("http-equiv","").lower()=="refresh":
                self.refresh.append(a.get("content",""))
        if tag not in _VOID:
            self.stack.append((tag,hidden,active,in_head,inert_tree))

    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in _VOID:self.handle_endtag(tag)

    def handle_endtag(self,tag):
        for n in range(len(self.stack)-1,-1,-1):
            if self.stack[n][0]==tag:
                del self.stack[n:]
                break

    def identity(self,page):
        if len(self.langs)!=1 or self.langs[0].lower()!=page["lang"].lower():
            return False
        return not self.markers or self.markers==[page["id"]]

    def fragment(self,fragment):
        if not fragment:return "ok"
        targets=self.ids.get(fragment) or self.names.get(fragment) or []
        return "ok" if len(targets)==1 else "ambiguous_fragment" if targets else "missing_fragment"
