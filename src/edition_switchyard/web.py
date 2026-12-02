"""Serve local browser assets and constrained audit operations. Uploaded sites are data; their HTML is never rendered."""
from __future__ import annotations
import base64
import binascii
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from importlib.resources import files
import json
import re
import secrets
import socket
import time

from .engine import RouteError
from .store import Desk,StoreError,MAX_ZIP,MAX_CONTRACT

_ASSETS={"/":("index.html","text/html; charset=utf-8"),"/press.css":("press.css","text/css"),
         "/press.js":("press.js","text/javascript"),"/folio.svg":("folio.svg","image/svg+xml")}


class Invalid(Exception):
    def __init__(self,status,code,msg):
        self.status,self.code,self.msg=status,code,msg


def check(v,why="Invalid request fields."):
    if not v: raise Invalid(400,"invalid_request",why)


def decode(v,limit):
    check(isinstance(v,str) and 0<len(v)<=4*((limit+2)//3),"Input is empty or exceeds its byte limit.")
    try: raw=base64.b64decode(v,validate=True)
    except (ValueError,binascii.Error): raise Invalid(400,"encoding","Could not decode local input.") from None
    check(0<len(raw)<=limit,"Input is empty or exceeds its byte limit.")
    return raw


class LocalServer(ThreadingHTTPServer):
    daemon_threads=True
    def get_request(self):
        sock,addr=super().get_request()
        sock.settimeout(20)
        return sock,addr


def make_server(workspace,host="127.0.0.1",port=8769):
    if host not in ("127.0.0.1","localhost"):
        raise ValueError("Only IPv4 loopback is supported.")
    desk=Desk(workspace); token=secrets.token_urlsafe(32); static=files("edition_switchyard").joinpath("static")

    class Handler(BaseHTTPRequestHandler):
        server_version="EditionSwitchyard"
        sys_version=""
        def log_message(self,*args): pass

        def send_data(self,status,kind,data,download=None):
            self.send_response(status)
            for k,v in {"Content-Type":kind,"Content-Length":str(len(data)),"Cache-Control":"no-store",
                "X-Content-Type-Options":"nosniff","X-Frame-Options":"DENY","Referrer-Policy":"no-referrer",
                "Cross-Origin-Resource-Policy":"same-origin","Content-Security-Policy":"default-src 'none'; "
                "style-src 'self'; script-src 'self'; img-src 'self'; connect-src 'self'; base-uri 'none'; "
                "form-action 'none'; frame-ancestors 'none'"}.items(): self.send_header(k,v)
            if download: self.send_header("Content-Disposition", 'attachment; filename="'+download+'"')
            self.end_headers();self.wfile.write(data)

        def reply(self,status,data):
            self.send_data(status,"application/json; charset=utf-8",json.dumps(data,ensure_ascii=True,allow_nan=False).encode())

        def guard(self,post):
            p=self.server.server_port;hosts={f"127.0.0.1:{p}",f"localhost:{p}"}
            if p==80:hosts.update(("127.0.0.1","localhost"))
            host=self.headers.get_all("Host",[]);origin=self.headers.get_all("Origin",[])
            if len(host)!=1 or host[0] not in hosts: raise Invalid(403,"host","Open the printed loopback URL.")
            if self.headers.get("Sec-Fetch-Site")=="cross-site" or (origin and origin!=["http://"+host[0]]):
                raise Invalid(403,"origin","Use the proof desk on its own local origin.")
            if post:
                ts=self.headers.get_all("X-Proof-Token",[])
                if origin!=["http://"+host[0]] or len(ts)!=1 or not secrets.compare_digest(ts[0].encode(),token.encode()):
                    raise Invalid(403,"session","Refresh the proof desk to continue.")

        def body(self):
            lengths=self.headers.get_all("Content-Length",[])
            check(len(lengths)==1 and re.fullmatch("[0-9]{1,10}",lengths[0]) and self.headers.get("Transfer-Encoding") is None)
            if self.headers.get_content_type()!="application/json":raise Invalid(415,"content_type","Send application/json.")
            length=int(lengths[0])
            if length>(87*1024*1024 if self.path=="/api/create" else 64*1024):
                self.reply(413,{"error":{"code":"too_large","message":"Request exceeds this operation's byte limit."}})
                self.close_connection=True
                try:
                    self.wfile.flush();self.connection.shutdown(socket.SHUT_WR)
                    n=min(length,512*1024);end=time.monotonic()+.75
                    while n and (left:=end-time.monotonic())>0:
                        self.connection.settimeout(left);chunk=self.rfile.read1(min(16384,n))
                        if not chunk: break
                        n-=len(chunk)
                except OSError:pass
                return None
            try: d=json.loads(self.rfile.read(length).decode("utf-8"))
            except (ValueError,RecursionError,UnicodeError):raise Invalid(400,"json","Expected UTF-8 JSON.") from None
            check(isinstance(d,dict));return d

        def action(self,b):
            op=self.path
            fields={"/api/create":"old new contract","/api/activate":"audit_id","/api/select":"audit_id ids revision",
                    "/api/export":"audit_id name revision","/api/download":"audit_id name kind","/api/recover":""}
            if op not in fields:raise Invalid(404,"not_found","No such operation.")
            check(set(b)==set(fields[op].split()))
            if "revision" in b:check(type(b["revision"]) is int and b["revision"]>=0)
            if op=="/api/create":return desk.create(decode(b["old"],MAX_ZIP),decode(b["new"],MAX_ZIP),decode(b["contract"],MAX_CONTRACT))
            if op=="/api/activate":return desk.activate(b["audit_id"])
            if op=="/api/select":return desk.select(b["audit_id"],b["ids"],if_revision=b["revision"])
            if op=="/api/export":return desk.export(b["audit_id"],name=b["name"],if_revision=b["revision"])
            if op=="/api/download":
                check(b["kind"] in ("zip","report"));data=desk.file(b["audit_id"],b["name"],b["kind"]);self.send_data(200,"application/octet-stream",data,"candidate.zip" if b["kind"]=="zip" else "report.json");return None
            return {"removed":len(desk.recover())}

        def handle_desk(self,post):
            try:
                self.guard(post)
                if post:
                    b=self.body()
                    if b is not None:
                        out=self.action(b)
                        if out is not None:self.reply(200,out)
                elif self.path=="/api/state":self.reply(200,{"token":token,**desk.state()})
                elif self.path in _ASSETS:
                    fn,kind=_ASSETS[self.path];self.send_data(200,kind,static.joinpath(fn).read_bytes())
                else:raise Invalid(404,"not_found","No such page.")
            except Invalid as e:self.reply(e.status,{"error":{"code":e.code,"message":e.msg}})
            except (RouteError,StoreError) as e:self.reply(409 if e.code in ("busy","export_exists","stale_revision") else 422,{"error":e.to_dict()})
            except (TimeoutError,BrokenPipeError,ConnectionResetError):pass
            except Exception:self.reply(500,{"error":{"code":"workspace_error","message":"Could not complete the operation. Check the local files, access permissions and disk space."}})

        def do_GET(self):self.handle_desk(False)
        def do_POST(self):self.handle_desk(True)
    return LocalServer(("127.0.0.1",port),Handler)


def serve(workspace,host="127.0.0.1",port=8769):
    with make_server(workspace,host,port) as srv:
        print(f"Edition Switchyard: http://127.0.0.1:{srv.server_port}/",flush=True)
        try:srv.serve_forever()
        except KeyboardInterrupt:pass
