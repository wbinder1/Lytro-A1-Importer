import base64, json, pathlib, struct, tempfile, threading, unittest, urllib.request, zipfile, io
import camera, server

class FakeBridge:
    def call(self,action,**kwargs):
        if action=='connect': return [dict(id='100PHOTO/IMG_0001',name='IMG_0001',folder='100PHOTO',camera_id='abc',date='2026-01-01T00:00:00Z',starred=False,rotation=0)]
        return True
    def file(self,id,extension):
        if extension=='STK': raise camera.Missing('not present')
        return {'RAW':b'raw bytes','TXT':b'{"test":true}','128':bytes([120,128,120,128])*8192}[extension]

class Tests(unittest.TestCase):
    def test_picture_list(self):
        record=struct.pack('<8s8sII4x4x4x4xIf48s28sI',b'PHOTO',b'IMG_',100,1,1,0.,b'abc',b'2026-01-01T00:00:00Z',8)
        data=struct.pack('<III',1,128,9)+b'\0'*72+record
        p=camera.parse_list(data)[0]; self.assertEqual(p['id'],'100PHOTO/IMG_0001'); self.assertEqual(p['rotation'],90);self.assertTrue(p['starred'])
        self.assertEqual(camera.parse_list(b''),[])
        with self.assertRaises(camera.CameraError): camera.parse_list(b'bad')
    def test_chunking(self):
        class Fake(camera.USB):
            def __init__(self): self.calls=[]
            def transfer(self,cmd,size=0,payload=None,direction=True):
                self.calls.append((cmd,size,payload))
                if cmd[0]==0xc6:return struct.pack('<I',70000)
                if cmd[0]==0xc4:return b'x'*size
                return b''
        f=Fake(); self.assertEqual(len(f.download(1,'file')),70000); self.assertEqual(f.calls[2][1],65536);self.assertEqual(struct.unpack_from('<I',f.calls[3][0],3)[0],65536)
    def test_png(self):
        p=server.png_thumb(bytes([120,128,120,128])*8192);self.assertEqual(p[:8],b'\x89PNG\r\n\x1a\n');self.assertEqual(struct.unpack_from('>II',p,16),(128,128))
    def test_http_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            server.LIBRARY=pathlib.Path(tmp);server.CAMERA=FakeBridge();server.PHOTOS.clear();server.THUMBS.clear()
            h=server.http.server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler);t=threading.Thread(target=h.serve_forever,daemon=True);t.start();url=f'http://127.0.0.1:{h.server_port}'
            def req(path,body=None):
                r=urllib.request.Request(url+path,headers={'X-Lytro-Token':server.TOKEN,'Content-Type':'application/json'},data=json.dumps(body).encode() if body is not None else None)
                return urllib.request.urlopen(r).read()
            try:
                self.assertIn(b'Lytro A1 Studio',req('/')); photos=json.loads(req('/api/connect',{}))['photos']; ident=photos[0]['id']; self.assertEqual(len(photos),1)
                self.assertTrue(req('/api/preview?id=100PHOTO%2FIMG_0001').startswith(b'\x89PNG'))
                result=json.loads(req('/api/import',{'id':ident,'stack':True})); self.assertEqual(len(result['warnings']),1)
                lib=json.loads(req('/api/library'))['photos']; self.assertTrue(lib[0]['complete']);self.assertEqual(len(lib),1)
                with zipfile.ZipFile(io.BytesIO(req('/api/zip?key='+result['key']))) as z:self.assertEqual(z.read('IMG_0001.RAW'),b'raw bytes')
                req('/api/import',{'id':ident,'stack':False}); self.assertEqual(len(json.loads(req('/api/library'))['photos']),1)
            finally:h.shutdown();h.server_close();t.join()
if __name__=='__main__':unittest.main()
