import http.client, pathlib, tempfile, threading, unittest, json
import server
from test_importer import FakeBridge

class PagesTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); server.LIBRARY=pathlib.Path(self.tmp.name); server.CAMERA=FakeBridge();server.PHOTOS.clear();server.THUMBS.clear();server.ALLOWED_ORIGIN='https://example.github.io'
        self.h=server.http.server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler);self.t=threading.Thread(target=self.h.serve_forever,daemon=True);self.t.start()
    def tearDown(self):
        self.h.shutdown();self.h.server_close();self.t.join();self.tmp.cleanup();server.ALLOWED_ORIGIN=None
    def req(self,method,path,origin='https://example.github.io',token=None,body=None,headers=None):
        h={'Origin':origin,**(headers or {})}
        if token is not None:h['X-Lytro-Token']=token
        if body is not None:h['Content-Type']='application/json';body=json.dumps(body)
        c=http.client.HTTPConnection('127.0.0.1',self.h.server_port);c.request(method,path,body=body,headers=h);r=c.getresponse();result=r.status,dict(r.getheaders()),r.read();c.close();return result
    def test_preflight(self):
        headers={'Access-Control-Request-Method':'POST','Access-Control-Request-Headers':'x-lytro-token,content-type','Access-Control-Request-Private-Network':'true'}
        code,h,_=self.req('OPTIONS','/api/connect',headers=headers);self.assertEqual(code,204);self.assertEqual(h['Access-Control-Allow-Origin'],server.ALLOWED_ORIGIN);self.assertEqual(h['Access-Control-Allow-Private-Network'],'true')
        code,h,_=self.req('OPTIONS','/api/connect',origin='https://evil.example',headers=headers);self.assertEqual(code,403);self.assertNotIn('Access-Control-Allow-Origin',h)
    def test_pairing_guards(self):
        self.assertEqual(self.req('GET','/api/library')[0],403)
        self.assertEqual(self.req('GET','/api/library?token='+server.TOKEN)[0],403)
        self.assertEqual(self.req('GET','/api/library',origin='https://evil.example',token=server.TOKEN)[0],403)
        code,h,b=self.req('GET','/');self.assertEqual(code,403);self.assertNotIn(server.TOKEN.encode(),b);self.assertNotIn('Access-Control-Allow-Origin',h)
        self.assertEqual(self.req('POST','/api/connect',token='incorrect',body={})[0],403)
    def test_hosted_workflow(self):
        token=server.TOKEN
        code,h,b=self.req('GET','/api/library',token=token);self.assertEqual(code,200);self.assertEqual(h['Access-Control-Allow-Origin'],server.ALLOWED_ORIGIN)
        code,h,b=self.req('POST','/api/connect',token=token,body={'transport':'wifi'});self.assertEqual(code,200);ident=json.loads(b)['photos'][0]['id']
        code,h,b=self.req('GET','/api/preview?id='+ident,token=token);self.assertEqual(code,200);self.assertTrue(b.startswith(b'\x89PNG'))
        code,h,b=self.req('POST','/api/import',token=token,body={'id':ident});self.assertEqual(code,200);key=json.loads(b)['key']
        code,h,b=self.req('GET','/api/zip?key='+key,token=token);self.assertEqual(code,200);self.assertTrue(b.startswith(b'PK'))
if __name__=='__main__':unittest.main()
