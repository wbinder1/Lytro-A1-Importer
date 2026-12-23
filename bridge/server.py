#!/usr/bin/env python3
import argparse, base64, hashlib, http.server, json, mimetypes, os, pathlib, secrets, subprocess, sys, threading, urllib.parse, webbrowser, zipfile, tempfile, re, struct, zlib
from camera import Camera, CameraError, Missing
ROOT=pathlib.Path(__file__).resolve().parent
TOKEN=secrets.token_urlsafe(24)
ALLOWED_ORIGIN=None
LOCK=threading.Lock(); CAMERA=None; PHOTOS={}; LIBRARY=None; THUMBS={}

def png_thumb(data):
    if len(data)==32769 and data[-1]==0: data=data[:-1]
    if len(data)!=32768: raise ValueError('Not a 128×128 YUY2 thumbnail')
    def clamp(x): return max(0,min(255,round(x)))
    raw=bytearray()
    for y in range(128):
        raw.append(0)
        for x in range(0,256,4):
            a,u,b,v=data[y*256+x:y*256+x+4]; u-=128; v-=128
            for l in (a,b): raw.extend((clamp(l+1.402*v),clamp(l-.344136*u-.714136*v),clamp(l+1.772*u)))
    def chunk(t,b): return struct.pack('>I',len(b))+t+b+struct.pack('>I',zlib.crc32(t+b)&0xffffffff)
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',128,128,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(raw))+chunk(b'IEND',b'')

class Bridge:
    def __init__(self,elevated):
        self.camera=None; self.proc=None
        if elevated:
            self.proc=subprocess.Popen(['sudo','-n',sys.executable,str(ROOT/'camera.py')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1)
        else: self.camera=Camera()
    def call(self,action,**kwargs):
        if self.camera: return self.camera.call(dict(action=action,**kwargs))
        if self.proc.poll() is not None: raise CameraError('Elevated USB helper stopped. Restart from Terminal.')
        self.proc.stdin.write(json.dumps(dict(action=action,**kwargs))+'\n'); self.proc.stdin.flush()
        line=self.proc.stdout.readline()
        if not line: raise CameraError('USB helper stopped responding')
        r=json.loads(line)
        if not r['ok']: raise (Missing if r.get('missing') else CameraError)(r['error'])
        return r['value']
    def file(self,id,extension): return base64.b64decode(self.call('file',id=id,extension=extension),validate=True)
    def close(self):
        if self.camera: self.camera.disconnect()
        if self.proc:
            self.proc.stdin.close()
            try: self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired: self.proc.terminate()

def atomic(path,data):
    tmp=path.with_name(path.name+'.part'); tmp.write_bytes(data); os.replace(tmp,path)

def key(p): return hashlib.sha256((p['id']+'|'+p['camera_id']+'|'+p['date']).encode()).hexdigest()[:16]
def location(p): return LIBRARY / (p['folder']+'_'+p['name']+'_'+key(p))
def files_at(d): return sorted(p.name for p in d.iterdir() if p.is_file() and p.suffix.upper() in ('.RAW','.TXT','.128','.STK','.PNG','.LFP','.JPG','.JPEG')) if d.is_dir() else []
def records():
    out=[]
    for d in LIBRARY.iterdir():
        if not d.is_dir() or d.is_symlink(): continue
        try:
            p=json.loads((d/'record.json').read_text()); p['files']=files_at(d); p['key']=d.name; p['complete']=any(x.endswith('.RAW') for x in p['files']) and any(x.endswith('.TXT') for x in p['files']); out.append(p)
        except (OSError,ValueError,KeyError): pass
    return sorted(out,key=lambda p:(p.get('date',''),p.get('name','')),reverse=True)

def safe_dir(k):
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,120}',k): raise ValueError('Invalid library item')
    d=LIBRARY/k
    if not d.is_dir() or d.is_symlink() or not (d/'record.json').is_file(): raise ValueError('Library item not found')
    return d

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,fmt,*args): print('[web]',fmt%args,flush=True)
    def valid(self):
        if self.headers.get('Host')!=f'127.0.0.1:{self.server.server_port}': return False
        origin=self.headers.get('Origin'); return not origin or origin==f'http://127.0.0.1:{self.server.server_port}' or (ALLOWED_ORIGIN is not None and origin==ALLOWED_ORIGIN)
    def cors(self):
        origin=self.headers.get('Origin')
        if ALLOWED_ORIGIN and origin==ALLOWED_ORIGIN:
            self.send_header('Access-Control-Allow-Origin',origin)
            self.send_header('Vary','Origin')
    def do_OPTIONS(self):
        if not self.valid() or not ALLOWED_ORIGIN or self.headers.get('Origin')!=ALLOWED_ORIGIN or not urllib.parse.urlsplit(self.path).path.startswith('/api/'):
            return self.fail('Origin not allowed',403)
        if self.headers.get('Access-Control-Request-Method') not in ('GET','POST'):
            return self.fail('Method not allowed',405)
        requested={x.strip().lower() for x in self.headers.get('Access-Control-Request-Headers','').split(',') if x.strip()}
        if not requested <= {'x-lytro-token','content-type'}:
            return self.fail('Headers not allowed',403)
        self.send_response(204); self.cors(); self.send_header('Access-Control-Allow-Methods','GET, POST, OPTIONS'); self.send_header('Access-Control-Allow-Headers','X-Lytro-Token, Content-Type'); self.send_header('Access-Control-Allow-Private-Network','true'); self.send_header('Cache-Control','no-store'); self.send_header('Content-Length','0'); self.end_headers()
    def send_bytes(self,data,typ='application/json',status=200,filename=None):
        self.send_response(status); self.send_header('Content-Type',typ); self.send_header('Content-Length',str(len(data))); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Referrer-Policy','no-referrer'); self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        if urllib.parse.urlsplit(self.path).path.startswith('/api/'): self.cors()
        if filename: self.send_header('Content-Disposition',f'attachment; filename="{filename}"')
        self.end_headers()
        try: self.wfile.write(data)
        except (BrokenPipeError,ConnectionResetError): pass
    def reply(self,obj,status=200): self.send_bytes(json.dumps(obj).encode(),status=status)
    def fail(self,e,status=400): self.reply({'error':str(e)},status)
    def do_GET(self):
        if not self.valid(): return self.fail('Invalid host',403)
        q=urllib.parse.urlsplit(self.path); params=urllib.parse.parse_qs(q.query); val=lambda k:params.get(k,[''])[0]
        try:
            if q.path=='/':
                if self.headers.get('Origin') not in (None, f'http://127.0.0.1:{self.server.server_port}'): return self.fail('Local page only',403)
                return self.send_bytes((ROOT/'index.html').read_text().replace('__TOKEN__',TOKEN).encode(),'text/html; charset=utf-8')
            if self.headers.get('X-Lytro-Token')!=TOKEN: return self.fail('Invalid session; reload the page',403)
            if q.path=='/api/library': return self.reply({'photos':records(),'path':str(LIBRARY)})
            if q.path=='/api/preview':
                ident=val('id')
                with LOCK:
                    if ident not in PHOTOS: raise ValueError('Scan camera first')
                    if ident not in THUMBS: THUMBS[ident]=png_thumb(CAMERA.file(ident,'128'))
                    return self.send_bytes(THUMBS[ident],'image/png')
            if q.path=='/api/file':
                d=safe_dir(val('key')); name=val('name')
                if name not in files_at(d) or (d/name).is_symlink(): raise ValueError('File not found')
                typ=mimetypes.guess_type(name)[0] or 'application/octet-stream'
                return self.send_bytes((d/name).read_bytes(),typ,filename=name if val('download')=='1' else None)
            if q.path=='/api/zip':
                d=safe_dir(val('key'))
                with tempfile.TemporaryFile() as f:
                    with zipfile.ZipFile(f,'w',zipfile.ZIP_STORED) as z:
                        for name in files_at(d):
                            if not (d/name).is_symlink(): z.write(d/name,name)
                    f.seek(0); return self.send_bytes(f.read(),'application/zip',filename=d.name+'.zip')
            return self.fail('Not found',404)
        except Exception as e: return self.fail(e)
    def do_POST(self):
        if not self.valid() or self.headers.get('X-Lytro-Token')!=TOKEN: return self.fail('Invalid session',403)
        try:
            n=int(self.headers.get('Content-Length','0'))
            if n<0 or n>65536: raise ValueError('Invalid request length')
            data=json.loads(self.rfile.read(n) or b'{}')
            with LOCK:
                if self.path=='/api/connect':
                    PHOTOS.clear(); THUMBS.clear(); photos=CAMERA.call('connect',transport=data.get('transport','usb')); PHOTOS.update((p['id'],p) for p in photos)
                    return self.reply({'photos':[dict(p,imported=(location(p)/(p['name']+'.RAW')).exists() and (location(p)/(p['name']+'.TXT')).exists()) for p in photos]})
                if self.path=='/api/disconnect':
                    CAMERA.call('disconnect'); PHOTOS.clear(); THUMBS.clear(); return self.reply({'ok':True})
                if self.path=='/api/import':
                    ident=data['id']
                    if ident not in PHOTOS: raise ValueError('Connect and scan camera first')
                    p=PHOTOS[ident]; d=location(p); d.mkdir(exist_ok=True)
                    if d.is_symlink(): raise ValueError('Unsafe library folder')
                    atomic(d/'record.json',json.dumps(p,indent=2).encode()); warnings=[]
                    for ext in ['RAW','TXT','128']+(['STK'] if data.get('stack') else []):
                        target=d/(p['name']+'.'+ext)
                        if target.is_file() and target.stat().st_size: continue
                        try: atomic(target,CAMERA.file(ident,ext))
                        except Missing:
                            warnings.append(ext+' not present on camera')
                            if ext in ('RAW','TXT'): raise CameraError('Required '+ext+' file missing; partial import kept')
                    tn=d/(p['name']+'.128')
                    if tn.exists():
                        try: atomic(d/(p['name']+'_thumbnail.PNG'),png_thumb(tn.read_bytes()))
                        except ValueError as e: warnings.append(str(e))
                    return self.reply({'ok':True,'warnings':warnings,'key':d.name,'files':files_at(d)})
            return self.fail('Not found',404)
        except Exception as e: return self.fail(e)

def main():
    global CAMERA,LIBRARY,ALLOWED_ORIGIN
    parser=argparse.ArgumentParser(); parser.add_argument('--library',default=str(pathlib.Path.home()/'Pictures'/'Lytro Imports')); parser.add_argument('--port',type=int,default=8765); parser.add_argument('--elevate-usb',action='store_true'); parser.add_argument('--no-browser',action='store_true'); parser.add_argument('--site',help='Trusted HTTPS GitHub Pages website URL'); args=parser.parse_args()
    site=None
    if args.site:
        try:
            u=urllib.parse.urlsplit(args.site.strip())
            if u.scheme!='https' or not u.hostname or u.username or u.password or u.query or u.fragment or u.port not in (None,443): raise ValueError()
            ALLOWED_ORIGIN='https://'+u.hostname.lower(); site=ALLOWED_ORIGIN+(u.path or '/')
        except ValueError: parser.error('--site must be an HTTPS website URL, without credentials, query or fragment')
    if os.geteuid()==0 and sys.platform=='darwin': sys.exit('Do not run the web server with sudo. Use --elevate-usb instead.')
    LIBRARY=pathlib.Path(args.library).expanduser().resolve(); LIBRARY.mkdir(parents=True,exist_ok=True)
    if args.elevate_usb:
        if subprocess.run(['sudo','-v']).returncode: sys.exit('USB permission request cancelled')
    CAMERA=Bridge(args.elevate_usb)
    try:
        server=http.server.ThreadingHTTPServer(('127.0.0.1',args.port),Handler); url=f'http://127.0.0.1:{server.server_port}/'; print(f'Lytro A1 Importer: {url}\nLibrary: {LIBRARY}\nPress Ctrl-C to quit.',flush=True)
        if site:
            print(f'Trusted website: {site}\nPairing code: {TOKEN}\nBridge port: {server.server_port}\nLocal fallback: {url}',flush=True)
        if not args.no_browser: webbrowser.open(site+'#'+urllib.parse.urlencode({'pair':TOKEN,'port':server.server_port}) if site else url)
        try: server.serve_forever()
        except KeyboardInterrupt: pass
        finally: server.server_close()
    finally: CAMERA.close()
if __name__=='__main__': main()
