#!/usr/bin/env python3
"""HomeAudioSync 0.5.0: independent local Mac remote using native Music routes.
Run in the logged-in Mac user's session. No third-party Python packages.
"""
import argparse, hmac, ipaddress, json, secrets, subprocess, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit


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
        raw = osa('''tell application "Music"
 set rows to {}
 repeat with d in every AirPlay device
  try
   set end of rows to ((name of d as text) & tab & (kind of d as text) & tab & (selected of d as text))
  end try
 end repeat
 set AppleScript's text item delimiters to linefeed
 return rows as text
end tell''')
        for line in raw.splitlines():
            cols = line.split("\t")
            if len(cols)==3:
                name,kind,selected=cols
                result["speakers"].append({"id":name,"name":name,"kind":kind,"connected":selected=="true"})
    except Exception as e:
        result["errors"].append("Music-Ausgabegeräte: " + str(e))
    try:
        result["music"]["volume"] = int(osa('tell application "Music" to get sound volume'))
    except Exception as e:
        result["errors"].append("Music-Lautstärke: " + str(e))
    return result

def audio_diagnostics():
    p = subprocess.run(["/usr/sbin/system_profiler","SPAudioDataType","-json"], capture_output=True,text=True,timeout=30)
    if p.returncode:
        raise RuntimeError(p.stderr.strip() or "system_profiler failed")
    return json.loads(p.stdout)

def command(data):
    a = data.get("action")
    if a in MUSIC:
        osa('tell application "Music" to ' + MUSIC[a])
    elif a in ("connect","disconnect"):
        sid = data.get("id")
        if not isinstance(sid,str) or not sid or len(sid)>256:
            raise ValueError("Invalid speaker name")
        osa('''on run argv
 tell application "Music"
  set matches to every AirPlay device whose name is (item 1 of argv)
  if (count of matches) is not 1 then error "Device name missing or ambiguous"
  set targetDevice to item 1 of matches
  set wanted to {}
  repeat with d in every AirPlay device
   if (name of d as text) is (item 1 of argv) then
    if (item 2 of argv) is "connect" then set end of wanted to contents of d
   else if selected of d is true then
    set end of wanted to contents of d
   end if
  end repeat
  if (count of wanted) is 0 then error "Select at least one output"
  set current AirPlay devices to wanted
 end tell
end run''',sid,a)
    elif a == "volume":
        v=data.get("value")
        if isinstance(v,bool) or not isinstance(v,int) or not 0<=v<=100:
            raise ValueError("Volume must be integer 0..100")
        osa('''on run argv
 tell application "Music" to set sound volume to (item 1 of argv as integer)
end run''',str(v))
    else:
        raise ValueError("Unknown action")
    return {"ok":True}

HTML = r'''<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1,viewport-fit=cover"><meta name="apple-mobile-web-app-capable" content="yes"><title>HomeAudioSync Mac</title><style>
:root{color-scheme:dark}*{box-sizing:border-box}body{background:#101817;color:#edf6f1;font:16px/1.5 system-ui;margin:0}main{max-width:620px;margin:auto;padding:24px 16px}section{border:1px solid #394c44;background:#1c2a27;border-radius:16px;padding:16px;margin:12px 0}h1{font-size:26px;margin:0}h2{font-size:19px;margin:0 0 12px}p,small{color:#b4c8bd}button,input{font:inherit;color:inherit;background:#283b35;border:1px solid #4a6056;padding:11px;border-radius:10px;min-height:44px}button{cursor:pointer}button.active{background:#91e4c4;color:#10271e}input[type=range]{width:100%;accent-color:#91e4c4}input[type=password]{width:100%}.row{display:flex;justify-content:space-between;align-items:center;gap:12px}.actions{display:flex;flex-wrap:wrap;gap:8px}.actions button{flex:1}#message{white-space:pre-wrap;overflow-wrap:anywhere}#speakers article{border-top:1px solid #394c44;padding:12px 0}</style></head>
<body><main><small>HOME AUDIO · MAC SERVER 0.5.0</small><h1>HomeAudioSync</h1><p>Apple Music auf dem Mac · Native macOS-Ausgabe</p><section><label for="key">Lokaler Zugriffsschlüssel</label><input id="key" type="password" autocomplete="off"><button id="login">Verbinden</button> <button id="logout">Abmelden</button><p id="message" role="status">Server-Schlüssel aus dem Mac-Terminal eingeben.</p></section><section><h2>Apple Music</h2><strong id="track">–</strong><p id="artist"></p><div class="actions"><button data-a="previous">Zurück</button><button data-a="play">Play</button><button data-a="pause">Pause</button><button data-a="next">Weiter</button></div><label for="master">Music-Gesamtlautstärke</label><input id="master" type="range" min="0" max="100" value="50" disabled></section><section><div class="row"><h2>Lautsprecher</h2><button id="refresh">Aktualisieren</button></div><div id="speakers">Noch keine Daten.</div><p>Auswahlstatus aus Music, kein akustischer Nachweis. Bluetooth separat in macOS koppeln. Latenzkorrektur noch nicht implementiert.</p></section><section><h2>macOS-Audiogeräte</h2><button id="diagnose">Gerätebericht laden</button><pre id="report" style="white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px"></pre><p>Der Bericht zeigt die vom System erkannten Audiogeräte. Er verändert keine Einstellungen.</p></section><small>Nur im eigenen vertrauenswürdigen Heimnetz verwenden. HTTP ist unverschlüsselt; keine Portfreigabe.</small></main>
<script>
const $=id=>document.getElementById(id);let token='',busy=false;try{token=sessionStorage.getItem('has-key')||''}catch{};$('key').value=token;
async function api(path,body){let o={headers:{'X-HomeAudio-Key':token}};if(body){o.method='POST';o.headers['Content-Type']='application/json';o.body=JSON.stringify(body)}let r=await fetch(path,o);let d=await r.json();if(!r.ok)throw Error(d.error||r.status);return d}
function message(m){$('message').textContent=m}
function render(d){$('track').textContent=d.music.title||d.music.state||'–';$('artist').textContent=d.music.artist||'';$('master').disabled=!Number.isInteger(d.music.volume);if(Number.isInteger(d.music.volume))$('master').value=d.music.volume;let el=$('speakers');el.replaceChildren();for(let s of d.speakers){let a=document.createElement('article'),r=document.createElement('div'),n=document.createElement('strong'),b=document.createElement('button'),v=document.createElement('input');r.className='row';n.textContent=s.name+' · '+s.kind;b.textContent=s.connected?'Ausgewählt · Entfernen':'Auswählen';if(s.connected)b.className='active';b.onclick=()=>act({action:s.connected?'disconnect':'connect',id:s.id});r.append(n,b);a.append(r);el.append(a)}if(!d.speakers.length)el.textContent='Keine Lautsprecher gemeldet.';message(d.errors.length?d.errors.join('\n'):'Verbunden · '+new Date().toLocaleTimeString())}
async function refresh(){if(busy||!token)return;busy=true;try{render(await api('/api/state'))}catch(e){message(String(e))}finally{busy=false}}
async function act(o){if(!token||busy)return;busy=true;try{await api('/api/action',o);render(await api('/api/state'))}catch(e){message(String(e))}finally{busy=false}}
$('login').onclick=()=>{token=$('key').value.trim();try{sessionStorage.setItem('has-key',token)}catch{}refresh()};$('logout').onclick=()=>{token='';$('key').value='';try{sessionStorage.removeItem('has-key')}catch{};$('speakers').textContent='Abgemeldet';$('track').textContent='–';$('artist').textContent='';$('report').textContent='';$('master').disabled=true;message('Abgemeldet')};$('refresh').onclick=refresh;$('master').onchange=()=>act({action:'volume',value:Number($('master').value)});$('diagnose').onclick=async()=>{if(!token)return;try{$('report').textContent=JSON.stringify(await api('/api/diagnostics'),null,2)}catch(e){message(String(e))}};document.querySelectorAll('[data-a]').forEach(b=>b.onclick=()=>act({action:b.dataset.a}));if(token)refresh();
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
        elif path=="/api/diagnostics":
            if not self.authorized():
                self.send_data(401,{"error":"Zugriff verweigert"})
            else:
                try:
                    self.send_data(200,audio_diagnostics())
                except Exception as e:
                    self.send_data(502,{"error":str(e)})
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
