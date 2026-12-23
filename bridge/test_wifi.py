import socket, struct, threading, unittest
from unittest.mock import patch
from camera import Camera, CameraError, Missing
from wifi import WiFi, HEADER, MAGIC, CHUNK

class WifiTests(unittest.TestCase):
    def test_wire_import(self):
        a,b=socket.socketpair(); a.settimeout(3); b.settimeout(3)
        record=struct.pack('<8s8sII4x4x4x4xIf48s28sI',b'PHOTO',b'IMG_',100,1,1,0.,b'abc',b'2026-01-01T00:00:00Z',8)
        photos=struct.pack('<III',1,128,9)+b'\0'*72+record
        raw=b'x'*(CHUNK+123); errors=[]; offsets=[]
        def read(n):
            result=b''
            while len(result)<n:
                chunk=b.recv(n-len(result))
                if not chunk: raise EOFError
                result+=chunk
            return result
        def fake():
            loaded=b''
            try:
                while True:
                    m,n,f,cmd,p=HEADER.unpack(read(28)); self.assertEqual(m,MAGIC)
                    payload=read(n) if not f&1 else b''
                    if cmd==b'\xc2\0':
                        if p[0]==2: loaded=photos; result=b''
                        elif p[0]==5:
                            self.assertEqual(payload[:3],b'abc'); content={b'1':raw,b'2':b'metadata',b'3':b'\x80'*32768,b'4':b''}[payload[3:4]]
                            loaded=struct.pack('<I',len(content))+content; result=payload
                        else: raise AssertionError('Unexpected operation')
                    elif cmd==b'\xc6\0': result=struct.pack('<I',len(loaded))
                    elif cmd==b'\xc4\0':
                        offset=struct.unpack_from('<I',p,1)[0]; offsets.append(offset); result=loaded[offset:offset+n]
                    else: raise AssertionError('Unexpected operation')
                    header=HEADER.pack(MAGIC,len(result),2,cmd,p)
                    b.sendall(header[:7]); b.sendall(header[7:]+result)
            except EOFError: pass
            except Exception as e: errors.append(e)
            finally: b.close()
        t=threading.Thread(target=fake);t.start();cam=Camera()
        try:
            with patch('wifi.socket.create_connection',return_value=a) as create:
                entries=cam.connect('wifi'); create.assert_called_once_with(('10.100.1.1',5679),timeout=8)
            ident=entries[0]['id']; self.assertEqual(cam.file(ident,'RAW'),raw);self.assertEqual(cam.file(ident,'TXT'),b'metadata');self.assertEqual(len(cam.file(ident,'128')),32768)
            with self.assertRaises(Missing):cam.file(ident,'STK')
            self.assertIn(CHUNK,offsets)
        finally:cam.disconnect();t.join(4)
        self.assertFalse(t.is_alive());self.assertFalse(errors,errors)
    def test_invalid_header(self):
        a,b=socket.socketpair();a.settimeout(2);b.settimeout(2)
        with patch('wifi.socket.create_connection',return_value=a): w=WiFi()
        try:
            b.sendall(HEADER.pack(b'BAD!',0,2,b'\xc2\0',bytes(14)))
            with self.assertRaises(CameraError):w.request(0xc2)
        finally:w.close();b.close()
if __name__=='__main__': unittest.main()
