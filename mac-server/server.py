#!/usr/bin/env python3
"""HomeAudioSync 0.4.0: local Mac remote; requires Music and Airfoil.
Run in the logged-in Mac user's session. No third-party Python packages.
"""
import argparse, hmac, ipaddress, json, secrets, subprocess, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
from pathlib import Path

MUSIC = {
    "play": "play", "pause": "pause", "next": "next track",
    "previous": "previous track",
}
LOCK = threading.Lock()
TOKEN = secrets.token_urlsafe(24)

def osa(script, *args):
    with LOCK:
        p = subprocess.run(["/usr/bin/osascript", "-e", script, "--", *args],
                           capture_output=True, text=True, timeout=20)
    if p.returncode:
        raise RuntimeError(p.stderr.strip() or "AppleScript failed")
    return p.stdout.rstrip("\n")

def state():
    result = {"music": {}, "speakers": [], "errors": []}
    try:
        raw = osa('''if application "Music" is running then
 tell application "Music"
  set st to player state as text
  try
   return st & linefeed & (name of current track) & linefeed & (artist of current track)
  on error
   return st
  end try
 end tell
else
 return "not running"
end if''').splitlines()
        result["music"] = {"state": raw[0] if raw else "", "title": raw[1] if len(raw)>1 else "", "artist": raw[2] if len(raw)>2 else ""}
    except Exception as e:
        result["errors"].append("Music: " + str(e))
    try:
        raw = osa('''tell application "Airfoil"
 set rows to {}
 repeat with s in every speaker
  set end of rows to ((id of s as text) & tab & (name of s as text) & tab & (connected of s as text) & tab & (volume of s as text))
 end repeat
 set AppleScript's text item delimiters to linefeed
 return rows as text
end tell''')
        for line in raw.splitlines():
            cols = line.split("\t")
            if len(cols)==4:
                sid,name,connected,volume=cols
                result["speakers"].append({"id":sid,"name":name,"connected":connected=="true","volume":float(volume.replace(",","."))})
    except Exception as e:
        result["errors"].append("Airfoil: " + str(e))
    return result

def command(data):
    a = data.get("action")
    if a in MUSIC:
        osa('tell application "Music" to ' + MUSIC[a])
    elif a == "source":
        osa('''set p to POSIX path of (path to application "Music")
tell application "Airfoil"
 set s to make new application source
 set application file of s to p
 set current audio source to s
end tell''')
    elif a in ("connect","disconnect","volume"):
        sid = data.get("id")
        if not isinstance(sid,str) or not sid or len(sid)>256:
            raise ValueError("Invalid speaker ID")
        # Script arguments are passed separately, never interpolated.
        lines = {"connect":"connect to s","disconnect":"disconnect from s",
                 "volume":"set volume of s to (item 2 of argv as real)"} 
        args=[sid]
        if a=="volume":
            v=data.get("value")
            if isinstance(v,bool) or not isinstance(v,(int,float)) or not 0<=v<=1:
                raise ValueError("Volume must be 0..1")
            args.append(str(v))
        osa('''on run argv
 tell application "Airfoil"
  set s to first speaker whose id is (item 1 of argv)
  '''+lines[a]+'''
 end tell
end run''',*args)
    else:
        raise ValueError("Unknown action")
    return {"ok":True}

HTML = r'''<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1,viewport-fit=cover"><meta name="apple-mobile-web-app-capable" content="yes"><title>HomeAudioSync Mac</title><style>
:root{color-scheme:dark}*{box-sizing:border-box}body{background:#101817;color:#edf6f1;font:16px/1.5 system-ui;margin:0}main{max-width:620px;margin:auto;padding:24px 16px}section{border:1px solid #394c44;background:#1c2a27;border-radius:16px;padding:16px;margin:12px 0}h1{font-size:26px;margin:0}h2{font-size:19px;margin:0 0 12px}p,small{color:#b4c8bd}button,input{font:inherit;color:inherit;background:#283b35;border:1px solid #4a6056;padding:11px;border-radius:10px;min-height:44px}button{cursor:pointer}button.active{background:#91e4c4;color:#10271e}input[type=range]{width:100%;accent-color:#91e4c4}input[type=password]{width:100%}.row{display:flex;justify-content:space-between;align-items:center;gap:12px}.actions{display:flex;flex-wrap:wrap;gap:8px}.actions button{flex:1}#message{white-space:pre-wrap;overflow-wrap:anywhere}#speakers article{border-top:1px solid #394c44;padding:12px 0}</style></head>
<body><main><small>HOME AUDIO · MAC SERVER 0.4.0</small><h1>HomeAudioSync</h1><p>Apple Music auf dem Mac · Airfoil als Audio-Engine</p><section><label for="key">Lokaler Zugriffsschlüssel</label><input id="key" type="password" autocomplete="off"><button id="login">Verbinden</button> <button id="logout">Abmelden</button><p id="message" role="status">Server-Schlüssel aus dem Mac-Terminal eingeben.</p></section><section><h2>Apple Music</h2><strong id="track">–</strong><p id="artist"></p><div class="actions"><button data-a="previous">Zurück</button><button data-a="play">Play</button><button data-a="pause">Pause</button><button data-a="next">Weiter</button></div><p><button data-a="source">Music als Airfoil-Quelle</button></p></section><section><div class="row"><h2>Lautsprecher</h2><button id="refresh">Aktualisieren</button></div><div id="speakers">Noch keine Daten.</div><p>Synchronisation und Feinabgleich erfolgen in Airfoil → Speakers → Advanced Speaker Options.</p></section><small>Nur im eigenen vertrauenswürdigen Heimnetz verwenden. HTTP ist unverschlüsselt; keine Portfreigabe.</small></main>
<script>
const $=id=>document.getElementById(id);let token='',busy=false;try{token=sessionStorage.getItem('has-key')||''}catch{};$('key').value=token;
async function api(path,body){let o={headers:{'X-HomeAudio-Key':token}};if(body){o.method='POST';o.headers['Content-Type']='application/json';o.body=JSON.stringify(body)}let r=await fetch(path,o);let d=await r.json();if(!r.ok)throw Error(d.error||r.status);return d}
function message(m){$('message').textContent=m}
function render(d){$('track').textContent=d.music.title||d.music.state||'–';$('artist').textContent=d.music.artist||'';let el=$('speakers');el.replaceChildren();for(let s of d.speakers){let a=document.createElement('article'),r=document.createElement('div'),n=document.createElement('strong'),b=document.createElement('button'),v=document.createElement('input');r.className='row';n.textContent=s.name;b.textContent=s.connected?'Verbunden · Trennen':'Verbinden';if(s.connected)b.className='active';b.onclick=()=>act({action:s.connected?'disconnect':'connect',id:s.id});r.append(n,b);v.type='range';v.min=0;v.max=100;v.value=Math.round(s.volume*100);v.setAttribute('aria-label','Lautstärke '+s.name);v.onchange=()=>act({action:'volume',id:s.id,value:Number(v.value)/100});a.append(r,v);el.append(a)}if(!d.speakers.length)el.textContent='Keine Lautsprecher gemeldet.';message(d.errors.length?d.errors.join('\n'):'Verbunden · '+new Date().toLocaleTimeString())}
async function refresh(){if(busy||!token)return;busy=true;try{render(await api('/api/state'))}catch(e){message(String(e))}finally{busy=false}}
async function act(o){if(!token||busy)return;busy=true;try{await api('/api/action',o);render(await api('/api/state'))}catch(e){message(String(e))}finally{busy=false}}
$('login').onclick=()=>{token=$('key').value.trim();try{sessionStorage.setItem('has-key',token)}catch{}refresh()};$('logout').onclick=()=>{token='';$('key').value='';try{sessionStorage.removeItem('has-key')}catch{};$('speakers').textContent='Abgemeldet';$('track').textContent='–';$('artist').textContent='';message('Abgemeldet')};$('refresh').onclick=refresh;document.querySelectorAll('[data-a]').forEach(b=>b.onclick=()=>act({action:b.dataset.a}));if(token)refresh();
</script></body></html>'''

class Handler(BaseHTTPRequestHandler):
    def send_data(self, status, data, mime="application/json; charset=utf-8"):
        payload = data.encode() if isinstance(data,str) else json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(payload)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY")
        self.end_headers()
        self.wfile.write(payload)
    def authorized(self):
        return hmac.compare_digest(self.headers.get("X-HomeAudio-Key",""),TOKEN)
    def do_GET(self):
        path=urlsplit(self.path).path
        if path=="/":
            self.send_data(200,HTML,"text/html; charset=utf-8")
        elif path=="/api/state":
            if not self.authorized():
                self.send_data(401,{"error":"Zugriffsschlüssel fehlt oder ist falsch"})
            else:
                self.send_data(200,state())
        else:
            self.send_data(404,{"error":"Not found"})
    def do_POST(self):
        if self.path!="/api/action":
            self.send_data(404,{"error":"Not found"});return
        if not self.authorized():
            self.send_data(401,{"error":"Zugriff verweigert"});return
        try:
            if self.headers.get_content_type()!="application/json":
                raise ValueError("JSON required")
            size=int(self.headers.get("Content-Length",0))
            if not 0<size<=4096: raise ValueError("Invalid length")
            data=json.loads(self.rfile.read(size))
            if not isinstance(data,dict): raise ValueError("Invalid request")
            self.send_data(200,command(data))
        except ValueError as e:
            self.send_data(400,{"error":str(e)})
        except Exception as e:
            self.send_data(502,{"error":str(e)})
    def log_message(self, fmt,*args):
        pass

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind",default="127.0.0.1",help="Mac LAN IPv4 address")
    parser.add_argument("--port",type=int,default=8765)
    args=parser.parse_args()
    addr=ipaddress.IPv4Address(args.bind)
    if not (addr.is_private or addr.is_loopback) or addr.is_unspecified:
        parser.error("Use a specific private LAN IPv4 address or 127.0.0.1")
    server=ThreadingHTTPServer((str(addr),args.port),Handler)
    print(f"HomeAudioSync: http://{addr}:{args.port}/\nZugriffsschlüssel: {TOKEN}\nNur im vertrauenswürdigen Heimnetz. Ctrl+C zum Beenden.",flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
if __name__=="__main__":
    main()
