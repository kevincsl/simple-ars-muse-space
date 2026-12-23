#!/usr/bin/env python3
"""Minimal shim: space <-> console local API (8300) + main-chat delivery notify.
No set/tunnel/report logic reimplemented; console owns it. api_version must be 1."""
import json, urllib.request, urllib.error, os, shutil, time, base64, re, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs, quote
CONSOLE="http://127.0.0.1:8300"; WORK=Path(__file__).parent
ALLOWED_POST={"/api/settings","/api/sets/create","/api/import","/api/samples/add","/api/ai/propose","/api/ai/revise","/api/ai/accept","/api/ai/discard","/api/class/start","/api/class/stop","/api/ai/check"}
def call(method,path,body=None):
    req=urllib.request.Request(CONSOLE+path,method=method,
        data=json.dumps(body or {}).encode() if method=="POST" else None,
        headers={"X-Console":"1","Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(req,timeout=30) as r:
            data=r.read(); return r.status, r.headers.get("Content-Type","application/json"), data, r.headers.get("Content-Disposition","")
    except urllib.error.HTTPError as e:
        return e.code,"application/json",e.read(),""
    except Exception as e:
        # Console down (e.g. VM replaced): request agent repair via wake file
        # watched by ars-wake hook (5s poll). Throttle writes to 1/30s.
        try:
            wf=WORK/"wake.json"
            if not wf.exists() or time.time()-wf.stat().st_mtime>30:
                wf.write_text(json.dumps({"reason":"console_unreachable","detail":str(e)[:200],"at":time.time()}))
        except Exception: pass
        return 502,"application/json",json.dumps({"error":"console_unreachable"}).encode(),""
class H(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def sendb(self,data,code=200,ctype="application/json"):
        if isinstance(data,(dict,list)): data=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type",ctype); self.send_header("Content-Length",str(len(data))); self.end_headers(); self.wfile.write(data)
    def do_GET(self):
        u=urlparse(self.path)
        if u.path=="/healthz": return self.sendb({"ok":True,"shim":True})
        if u.path=="/state":
            s,c,d,_=call("GET","/api/state")
            if s==200:
                st=json.loads(d)
                if st.get("api_version")!=1: return self.sendb({"error":"api_version_mismatch","api_version":st.get("api_version")},502)
                st.get("settings",{}).pop("presenter_key",None)
                return self.sendb(st)
            return self.sendb(d,s,c)
        if u.path=="/export":
            stem=parse_qs(u.query).get("stem",[""])[0]
            s,c,d,cd=call("GET","/api/export?stem="+quote(stem))
            if s!=200: return self.sendb(d,s,c)
            import re
            m=re.search(r'filename="([^"]+)"',cd) or re.search(r"filename=([^;]+)",cd)
            name=(m.group(1).strip() if m else "set.yaml")
            out=WORK/"exports"/name; out.parent.mkdir(exist_ok=True); out.write_bytes(d)
            self.notify({"kind":"export","files":[str(out)]})
            return self.sendb({"ok":True,"filename":name,"sent_to_main_chat":True})
        self.sendb({"error":"not_found"},404)
    def notify(self,obj):
        # Per-notification queue file, never a shared notify.json: two
        # rapid deliveries (report, then results zip) must both survive
        # until the 5s hook poll. Atomic tmp+rename, oldest first by name.
        obj["at"]=time.time()
        q=WORK/"notify.d"; q.mkdir(exist_ok=True)
        name=f"{int(obj['at']*1000):013d}-{uuid.uuid4().hex[:8]}.json"
        tmp=q/(name+".tmp"); tmp.write_text(json.dumps(obj,ensure_ascii=False))
        tmp.replace(q/name)
    def permission_notify(self,reason):
        # Free Pinggy picks a random high port each session; the gate check
        # to that host:port raises a Muse permission card that is silent on
        # mobile. Alert main chat so teacher knows to approve it.
        try:
            marker=WORK/".permission-notify-at"
            if marker.exists() and time.time()-marker.stat().st_mtime<300: return
            marker.write_text(str(time.time()))
            # One language, the teacher's ui_language, never bilingual.
            if self.ui_language()=="zh-TW":
                msg="ARS 開課中：若畫面停在 tunnel 測試，請檢查 Muse 是否有等待核准的 permission card（免費 Pinggy 每次 port 不同），核准最寬 scope 後會自動繼續。手機版 card 可能不會跳出提示，請到主聊天室/權限頁查看。"
            else:
                msg="ARS class is starting: if the page stays on testing the connection, check whether Muse has a permission card waiting for approval (free Pinggy uses a different port each time). Approve the widest scope and it will continue automatically. On mobile the card may not pop up; check the main chat / permissions page."
            self.notify({"kind":"permission","reason":reason,"message":msg})
        except Exception: pass
    def settings(self):
        try: return json.loads((WORK/"data/settings.json").read_text())
        except Exception: return {}
    def tunnel_mode(self): return self.settings().get("tunnel","")
    def ui_language(self): return self.settings().get("ui_language","en")
    def do_POST(self):
        u=urlparse(self.path); n=int(self.headers.get("Content-Length",0))
        try: body=json.loads(self.rfile.read(n) or b"{}")
        except Exception: return self.sendb({"error":"bad_json"},400)
        if u.path=="/send-results":
            s,c,d,_=call("GET","/api/state"); st=json.loads(d); res=(st.get("class") or {}).get("results") or {}
            files=[p for p in [res.get("report"),res.get("zip")] if p and Path(p).exists()]
            if not files: return self.sendb({"error":"no_results","results":res},409)
            self.notify({"kind":"results","files":files}); return self.sendb({"ok":True,"files":[Path(f).name for f in files]})
        if u.path=="/hosted":
            method=body.get("method"); path=body.get("path") or ""
            if method not in ("GET","POST") or not path.startswith("/api/") or "://" in path or path.startswith("/api//"):
                return self.sendb({"error":"bad_path"},400)
            s,c,d,_=call(method,path,body.get("body") if method=="POST" else None)
            if method=="POST" and path.startswith("/api/class/start") and self.tunnel_mode()=="pinggy":
                self.permission_notify("class_start_free_pinggy")
            try: data=json.loads(d)
            except Exception: data={}
            try:
                ts=((data.get("class") or {}).get("tunnel_status") or {})
                if ts.get("code")=="connection_blocked": self.permission_notify("connection_blocked")
            except Exception: pass
            try: data=json.loads(d)
            except Exception: data={"error":"non_json","detail":d.decode(errors="replace")[:500]}
            return self.sendb({"status":s,"data":data})
        if u.path=="/save-file":
            name=re.sub(r"[^A-Za-z0-9._\-\u4e00-\u9fff]","_",Path(body.get("filename") or "file").name) or "file"
            try: raw=base64.b64decode(body.get("data") or "",validate=True)
            except Exception: return self.sendb({"error":"bad_base64"},400)
            if len(raw)>20*1024*1024: return self.sendb({"error":"too_large"},413)
            out=WORK/"exports"/name; out.parent.mkdir(exist_ok=True)
            if out.exists(): out=WORK/"exports"/f"{int(time.time())}-{name}"
            out.write_bytes(raw); self.notify({"kind":"export","files":[str(out)]})
            return self.sendb({"ok":True,"filename":out.name,"sent_to_main_chat":True})
        if u.path in ALLOWED_POST:
            s,c,d,_=call("POST",u.path,body); return self.sendb(d,s,c)
        self.sendb({"error":"not_found"},404)
if __name__=="__main__":
    ThreadingHTTPServer(("127.0.0.1",8100),H).serve_forever()
