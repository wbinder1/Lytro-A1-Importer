"""Read-only first-generation Lytro Wi-Fi protocol.
Reference: https://optics.miloush.net/lytro/TheProtocols.Commands.aspx
No third-party modules or camera modifications.
"""
import socket, struct
from camera import CameraError, Missing, MAX

HOST='10.100.1.1'
PORT=5679
HEADER=struct.Struct('<4sII2s14s')
MAGIC=b'\xaf\x55\xaa\xfa'
CHUNK=256*1024

class WiFi:
    def __init__(self):
        self.sock=None
        try:
            self.sock=socket.create_connection((HOST,PORT),timeout=8)
            self.sock.settimeout(20)
        except OSError as e:
            self.close()
            raise CameraError(f'Cannot reach Lytro at {HOST}:{PORT}: {e}. Enable Wi-Fi on the camera and join its network on your Mac.') from e
    def close(self):
        if self.sock:
            self.sock.close(); self.sock=None
    def exact(self,n):
        data=bytearray()
        while len(data)<n:
            part=self.sock.recv(min(n-len(data),65536))
            if not part: raise CameraError('Camera closed Wi-Fi connection')
            data.extend(part)
        return bytes(data)
    def request(self,op,params=b'',payload=b'',size=None):
        cmd=bytes((op,0)); params=params.ljust(14,b'\0')
        if len(params)!=14 or (size is not None and payload): raise CameraError('Invalid Wi-Fi request')
        try:
            self.sock.sendall(HEADER.pack(MAGIC,len(payload) if size is None else size,0 if size is None else 1,cmd,params)+payload)
            magic,n,flags,reply,reply_params=HEADER.unpack(self.exact(HEADER.size))
            if magic!=MAGIC or reply!=cmd or not flags&2 or flags&1 or reply_params!=params or n>CHUNK or (size is not None and n>size):
                raise CameraError('Unexpected Wi-Fi response; disconnect and retry')
            return self.exact(n)
        except OSError as e:
            raise CameraError(f'Wi-Fi transfer interrupted: {e}. Re-enable camera Wi-Fi and reconnect.') from e
    def download(self,kind,path=None):
        payload=path.encode('ascii')+b'\0' if path is not None else b''
        echo=self.request(0xc2,bytes([kind]),payload)
        if payload and not echo: raise Missing('File not present on camera')
        if payload and echo!=payload: raise CameraError('Unexpected camera file acknowledgement')
        length=self.request(0xc6,b'\0',size=4)
        if len(length)!=4: raise CameraError('Invalid Wi-Fi file length')
        total=struct.unpack('<I',length)[0]
        if not total:
            if kind==2: return b''
            raise Missing('File not present on camera')
        if total>MAX: raise CameraError('Unexpected Wi-Fi file size; stopped safely')
        data=bytearray()
        while len(data)<total:
            chunk=self.request(0xc4,struct.pack('<BI',1,len(data)),size=min(CHUNK,total-len(data)))
            if not chunk: raise CameraError('Incomplete Wi-Fi download')
            data.extend(chunk)
        return bytes(data)
    def picture(self,ident,extension):
        formats={'RAW':'1','TXT':'2','128':'3','STK':'4'}
        if not ident or not ident.isascii() or '\0' in ident: raise CameraError('Invalid camera picture ID')
        data=self.download(5,ident+formats[extension])
        if len(data)<4: raise CameraError('Invalid Wi-Fi picture data')
        n=struct.unpack_from('<I',data)[0]
        if not n: raise Missing('Picture format not present on camera')
        if n!=len(data)-4: raise CameraError('Wi-Fi picture length mismatch')
        return data[4:]
