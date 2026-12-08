"""Read-only mapping of URL paths under a fixed mount to ordinary ZIP members."""
from copy import copy
from hashlib import sha256
import io
from urllib.parse import quote, unquote, urljoin, urlsplit
import re
import stat
import zipfile
import zlib
from ._html import Document, RouteError


def member_key(name):
    parts=name.split("/")
    if (not name or len(name)>512 or not name.isprintable() or "\\" in name or ":" in name
            or any(p in ("",".","..") for p in parts)):
        raise RouteError("unsafe_member","Unsafe or ambiguous ZIP member path.")
    return name


class Site:
    def __init__(self,data):
        if not isinstance(data,bytes) or not 0<len(data)<=32<<20:
            raise RouteError("archive_limit","Supply a nonempty ZIP of no more than 32 MiB.")
        self.raw=data
        try:
            self.zip=zipfile.ZipFile(io.BytesIO(data))
        except (OSError,ValueError,zipfile.BadZipFile,NotImplementedError):
            raise RouteError("invalid_archive","Unreadable site ZIP.") from None
        infos=self.zip.infolist();self.files={};self.docs={};self.sha={};self.parsed=0
        if len(infos)>4096 or sum(i.file_size for i in infos)>128<<20:
            raise RouteError("archive_limit","ZIP exceeds 4,096 entries or 128 MiB uncompressed.")
        names=set();leaves=set()
        for i in infos:
            path=member_key(i.orig_filename[:-1] if i.orig_filename.endswith("/") else i.orig_filename)
            if i.filename!=i.orig_filename or path.casefold() in names:
                raise RouteError("ambiguous_member","ZIP member names collide or are ambiguous.")
            names.add(path.casefold())
            mode=stat.S_IFMT(i.external_attr>>16)
            if (i.is_dir() and i.file_size!=0 or i.create_system==3 and (mode not in (0,stat.S_IFREG,stat.S_IFDIR)
                    or mode==stat.S_IFDIR and not i.is_dir()) or i.flag_bits&1
                    or i.compress_type not in (zipfile.ZIP_DEFLATED,zipfile.ZIP_STORED)):
                raise RouteError("unsupported_member","Only ordinary, unencrypted stored/deflated members are supported.")
            if not i.is_dir():
                self.files[path]=i;leaves.add(path.casefold())
        if any("/".join(p.split("/")[:k]) in leaves for p in names for k in range(1,p.count("/")+1)):
            raise RouteError("ambiguous_member","ZIP uses a file as a directory.")

    def read(self,name):
        try:
            return self.zip.read(self.files[name])
        except (OSError,EOFError,ValueError,RuntimeError,zipfile.BadZipFile,zlib.error):
            raise RouteError("invalid_archive","ZIP member is damaged or unreadable.") from None

    def document(self,name):
        if name not in self.docs:
            if self.files[name].file_size>1<<20 or self.parsed+self.files[name].file_size>12<<20:
                raise RouteError("html_limit","At most 1 MiB per HTML document and 12 MiB total per archive.")
            raw=self.read(name)
            self.docs[name]=Document(raw)
            self.sha[name]=sha256(raw).hexdigest()
            self.parsed+=len(raw)
        return self.docs[name]

    def replaced(self,updates):
        if not updates:return self.raw
        out=io.BytesIO()
        with zipfile.ZipFile(out,"w") as newer:
            newer.comment=self.zip.comment
            for member in self.zip.infolist():
                data=b"" if member.is_dir() else updates.get(member.filename)
                if data is None:data=self.read(member.filename)
                newer.writestr(copy(member),data)
        result=out.getvalue()
        if len(result)>32<<20:
            raise RouteError("archive_limit","Repaired ZIP exceeds the input limit.")
        return result


class Navigation(Exception):
    def __init__(self,code):
        self.code=code


def _decode(s):
    if re.search(r"%(?![0-9a-fA-F]{2})",s):
        raise Navigation("unsupported_navigation")
    try:
        return unquote(s,encoding="utf-8",errors="strict")
    except UnicodeError:
        raise Navigation("unsupported_navigation") from None


def _origin(value):
    if value.username is not None or value.password is not None:
        raise Navigation("outside_mount")
    scheme=value.scheme.lower()
    port=value.port
    if port is None:port={"http":80,"https":443}.get(scheme)
    return scheme,value.hostname,port


def resolve(mount,origin,source,href):
    """Return a same-origin absolute path and decoded fragment; no I/O."""
    if not isinstance(href,str) or len(href)>2048:
        raise Navigation("unsupported_navigation")
    if any(ord(c)<32 or ord(c)==127 for c in href) or "\\" in href:
        raise Navigation("unsupported_navigation")
    try:
        ref=urlsplit(href.strip())
        if (ref.scheme and (ref.scheme.lower() not in ("http","https") or not ref.netloc)
                or "//" in ref.path or href.strip().startswith("///")):
            raise Navigation("unsupported_navigation")
        value=urlsplit(urljoin(origin+source,href.strip()))
        home=urlsplit(origin)
        if _origin(value)!=_origin(home):
            raise Navigation("outside_mount")
        if value.query:
            raise Navigation("unsupported_navigation")
        path=value.path or "/"
        if re.search(r"%(?:2f|5c|00)",path,re.I) or "//" in path:
            raise Navigation("unsupported_navigation")
        pieces=[_decode(p) for p in path.split("/")]
        if any(p in (".","..") or any(ord(ch)<32 or ord(ch)==127 for ch in p) for p in pieces):
            raise Navigation("unsupported_navigation")
        norm=quote("/".join(pieces),safe="/-._~!$&'()*+,;=:@")
        mount_root=mount.rstrip("/")
        if norm!=mount_root and not norm.startswith(mount):
            raise Navigation("outside_mount")
        fragment=_decode(value.fragment)
        if any(ord(ch)<32 or ord(ch)==127 for ch in fragment):
            raise Navigation("unsupported_navigation")
        return norm,fragment
    except (ValueError,UnicodeError):
        raise Navigation("unsupported_navigation") from None


def to_member(mount,path):
    if not path.startswith(mount):
        return None
    relative=_decode(path[len(mount):])
    return relative+"index.html" if path.endswith("/") else relative


def printed(path,frag=""):
    return path+("#"+quote(frag,safe="-._~") if frag else "")
