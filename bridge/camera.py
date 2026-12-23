"""Read-only Lytro F01/A1 USB bridge. No Python packages required.
Protocol references: https://ljirkovsky.wordpress.com/2015/03/16/lytro-protocol/
https://optics.miloush.net/lytro/TheProtocols.Commands.aspx
https://github.com/lonetech/pyly (public-domain implementation reference).
"""
import ctypes as C, ctypes.util, os, struct, re, sys, json, base64

VID, PID = 0x24cf, 0x00a1
CHUNK = 65536
MAX = 64 * 1024 * 1024
class CameraError(Exception): pass
class Missing(CameraError): pass

def library():
    candidates = [os.environ.get('LYTRO_LIBUSB'), '/opt/homebrew/lib/libusb-1.0.dylib', '/usr/local/lib/libusb-1.0.dylib', ctypes.util.find_library('usb-1.0'), 'libusb-1.0.so.0']
    for name in filter(None,candidates):
        try: return C.CDLL(name)
        except OSError: pass
    raise CameraError('libusb not found. On Mac run: brew install libusb')

class USB:
    def __init__(self):
        self.lib=library(); self.ctx=C.c_void_p(); self.handle=None; self.claimed=False; self.detached=False; self.tag=0
        P=C.c_void_p; I=C.c_int; U=C.c_uint; H=C.c_uint16
        for n,args,rest in [('init',[C.POINTER(P)],I),('exit',[P],None),('open_device_with_vid_pid',[P,H,H],P),('close',[P],None),('claim_interface',[P,I],I),('release_interface',[P,I],I),('kernel_driver_active',[P,I],I),('detach_kernel_driver',[P,I],I),('attach_kernel_driver',[P,I],I),('bulk_transfer',[P,C.c_ubyte,P,I,C.POINTER(I),U],I),('error_name',[I],C.c_char_p)]:
            f=getattr(self.lib,'libusb_'+n); f.argtypes=args; f.restype=rest
        self.check(self.lib.libusb_init(C.byref(self.ctx)), 'Initialize USB')
        try:
            self.handle=self.lib.libusb_open_device_with_vid_pid(self.ctx,VID,PID)
            if not self.handle: raise CameraError('Lytro A1 (24cf:00a1) not accessible. Check USB cable, power, and permissions.')
            active=self.lib.libusb_kernel_driver_active(self.handle,0)
            if active==1:
                result=self.lib.libusb_detach_kernel_driver(self.handle,0)
                self.detached=result==0
            result=self.lib.libusb_claim_interface(self.handle,0)
            if result<0 and not self.detached:
                # On macOS libusb may not report the active driver before capture.
                self.detached=self.lib.libusb_detach_kernel_driver(self.handle,0)==0
                if self.detached: result=self.lib.libusb_claim_interface(self.handle,0)
            self.check(result,'Claim camera USB interface (close other camera apps; try elevated USB mode if needed)')
            self.claimed=True
        except BaseException:
            self.close(); raise
    def check(self,r,action):
        if r<0: raise CameraError(f'{action}: {self.lib.libusb_error_name(r).decode()} ({r})')
    def close(self):
        if self.handle:
            if self.claimed: self.lib.libusb_release_interface(self.handle,0)
            if self.detached: self.lib.libusb_attach_kernel_driver(self.handle,0)
            self.lib.libusb_close(self.handle); self.handle=None
        if self.ctx: self.lib.libusb_exit(self.ctx); self.ctx=C.c_void_p()
    def write(self,data):
        buf=C.create_string_buffer(data); n=C.c_int()
        self.check(self.lib.libusb_bulk_transfer(self.handle,2,buf,len(data),C.byref(n),5000),'USB write')
        if n.value!=len(data): raise CameraError('Short USB write')
    def read(self,length):
        buf=C.create_string_buffer(length); n=C.c_int()
        self.check(self.lib.libusb_bulk_transfer(self.handle,0x82,buf,length,C.byref(n),15000),'USB read')
        return buf.raw[:n.value]
    def transfer(self,command, size=0, payload=None, direction=True):
        self.tag=(self.tag+1)&0xffffffff
        if payload is not None: size=len(payload); direction=False
        self.write(struct.pack('<4sIIBBB16s',b'USBC',self.tag,size,128 if direction else 0,0,len(command),command))
        if payload: self.write(payload)
        data=b''; status=None
        if direction and size:
            data=self.read(size)
            # A short/empty data phase may return the CSW on the first read.
            if len(data)==13 and data[:4]==b'USBS' and struct.unpack_from('<I',data,4)[0]==self.tag:
                status,data=data,b''
        if status is None: status=self.read(13)
        if len(status)!=13: raise CameraError('Malformed USB status packet; reconnect camera')
        sig,tag,residue,code=struct.unpack('<4sIIB',status)
        if sig!=b'USBS' or tag!=self.tag or code!=0: raise CameraError(f'Camera rejected command (status {code}); reconnect camera')
        if direction and size and len(data)+residue!=size: raise CameraError('USB transfer length mismatch; reconnect camera')
        return data
    def command(self,op,kind,offset=0):
        # 12-byte CDB used by the original USB protocol. Optional 16-byte variant
        # documented by pyly; choose before connecting, never retry automatically.
        n=16 if os.environ.get('LYTRO_CDB')=='16' else 12
        return struct.pack('<BBBI',op,0,kind,offset).ljust(n,b'\0')
    def download(self,kind,path=None):
        payload=path.encode('ascii')+b'\0' if path is not None else b''
        self.transfer(self.command(0xc2,kind),payload=payload)
        length=self.transfer(self.command(0xc6,0),size=4)
        if len(length)!=4: raise CameraError('Invalid camera file length')
        total=struct.unpack('<I',length)[0]
        if not total:
            if kind==2: return b''
            raise Missing('File not present on camera')
        if total>MAX: raise CameraError(f'Unexpected file size {total}; stopped safely')
        result=bytearray()
        while len(result)<total:
            size=min(CHUNK,total-len(result))
            data=self.transfer(self.command(0xc4,1,len(result)),size=size)
            if not data or len(data)>size: raise CameraError('Incomplete file transfer')
            result.extend(data)
        return bytes(result)

def parse_list(data):
    if not data: return []
    if len(data)<12: raise CameraError('Invalid picture list')
    version,itemsize,count=struct.unpack_from('<III',data)
    start=12+8*count
    if version!=1 or not 128<=itemsize<=4096 or count>100 or start>len(data): raise CameraError('Unrecognized picture list layout')
    # Known first-generation records have 128 bytes; use declared stride when valid.
    stride=itemsize if (len(data)-start)%itemsize==0 else 128
    if (len(data)-start)%stride: raise CameraError('Truncated picture list')
    out=[]
    for offset in range(start,len(data),stride):
        b=data[offset:offset+128]
        def string(a,z): return b[a:z].split(b'\0',1)[0].decode('ascii','replace')
        postfix,prefix=string(0,8),string(8,16)
        folder,num=struct.unpack_from('<II',b,16)
        if not re.fullmatch(r'[A-Za-z0-9_]{1,8}',postfix) or not re.fullmatch(r'[A-Za-z0-9_]{1,8}',prefix) or folder>999 or num>99999999: raise CameraError('Unrecognized picture filename')
        name=f'{prefix}{num:04}'; directory=f'{folder:03}{postfix}'
        ident=string(48,96); date=string(96,124); rotation=struct.unpack_from('<I',b,124)[0]
        out.append(dict(id=f'{directory}/{name}', name=name, folder=directory, camera_id=ident, date=date, starred=bool(struct.unpack_from('<I',b,40)[0]), rotation={1:0,8:90,3:180,6:270}.get(rotation,0)))
    return out

class Camera:
    def __init__(self): self.usb=None; self.photos={}
    def disconnect(self):
        if self.usb: self.usb.close()
        self.usb=None; self.photos={}
    def connect(self,transport='usb'):
        self.disconnect()
        if transport=='wifi':
            from wifi import WiFi
            self.usb=WiFi()
        elif transport=='usb': self.usb=USB()
        else: raise CameraError('Unsupported connection method')
        try:
            photos=parse_list(self.usb.download(2)); self.photos={p['id']:p for p in photos}; return photos
        except BaseException: self.disconnect(); raise
    def file(self,ident,extension):
        if not self.usb or ident not in self.photos: raise CameraError('Connect and scan camera first')
        if extension not in ('RAW','TXT','128','STK'): raise CameraError('Unsupported file type')
        p=self.photos[ident]; path='I:\\DCIM\\'+p['folder']+'\\'+p['name']+'.'+extension
        try:
            if hasattr(self.usb,'picture'): return self.usb.picture(p['camera_id'],extension)
            return self.usb.download(1,path)
        except Missing: raise
        except BaseException: self.disconnect(); raise
    def call(self,request):
        action=request['action']
        if action=='connect': return self.connect(request.get('transport','usb'))
        if action=='disconnect': self.disconnect(); return True
        if action=='file': return base64.b64encode(self.file(request['id'],request['extension'])).decode('ascii')
        raise CameraError('Unknown USB operation')

def worker():
    camera=Camera()
    try:
        for line in sys.stdin:
            try: response={'ok':True,'value':camera.call(json.loads(line))}
            except Exception as e: response={'ok':False,'error':str(e),'missing':isinstance(e,Missing)}
            print(json.dumps(response),flush=True)
    finally: camera.disconnect()
if __name__=='__main__':
    sys.modules['camera']=sys.modules[__name__]
    worker()
