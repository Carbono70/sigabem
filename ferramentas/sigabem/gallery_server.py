"""Standalone Gallery tool, sharing the Editor's authoritative media catalogue."""
import argparse
import secrets
from pathlib import Path
from http.server import ThreadingHTTPServer
from urllib.parse import urlparse
import json
import re
from server import Handler,Store,Problem,ROOT
from gallery_service import Gallery

class GalleryHandler(Handler):
    def send_file(self,path,mime,filename=None):
        requested=self.headers.get('Range')
        if not requested or not mime.startswith(('video/','audio/')):return super().send_file(path,mime,filename)
        size=path.stat().st_size;match=re.fullmatch(r'bytes=(\d*)-(\d*)',requested)
        try:
            if not match or not any(match.groups()):raise ValueError()
            left,right=match.groups();start=int(left) if left else max(0,size-int(right));end=min(int(right),size-1) if left and right else size-1
            if start>end or start>=size:raise ValueError()
        except ValueError:
            self.send_response(416);self.send_header('Content-Range',f'bytes */{size}');self.send_header('Content-Length','0');self.end_headers();return
        self.send_response(206);self.send_header('Content-Type',mime);self.send_header('Cache-Control','no-store');self.send_header('Accept-Ranges','bytes');self.send_header('Content-Range',f'bytes {start}-{end}/{size}');self.send_header('Content-Length',str(end-start+1));self.end_headers()
        with path.open('rb') as file:
            file.seek(start);remaining=end-start+1
            while remaining:
                chunk=file.read(min(1024*1024,remaining))
                if not chunk:break
                self.wfile.write(chunk);remaining-=len(chunk)

    def do_GET(self):
        try:
            self.check_local();path=urlparse(self.path).path
            if path=='/api/gallery/health':return self.send({'app_id':'sigabem-gallery','workspace':str(self.store.root),'busy':any(j['status']=='running' for j in self.server.gallery.jobs())})
            if path=='/api/gallery/state':return self.send(self.server.gallery.status())
            if path.startswith('/api/gallery/safe-video/'):
                from gallery_vision import safe_video_for_store
                return self.send_file(safe_video_for_store(self.store,path.rsplit('/',1)[-1]),'video/mp4')
            if path.startswith('/api/gallery/visual-frame/'):
                parts=path.split('/');h=parts[-2];frame=parts[-1]
                if not re.fullmatch('[0-9a-f]{64}',h) or not re.fullmatch(r'\d+\.\d{3}\.jpg',frame):raise Problem('Quadro inválido.')
                from gallery_vision import media_settings,mask_signature
                d=media_settings(self.store,h)
                if d.get('visual',{}).get('privacy_masks_signature')!=mask_signature(d.get('privacy_masks',[])):raise Problem('Reanalise os quadros após alterar o borramento.',409)
                source=self.server.gallery.root/'visual-frames'/h/frame
                if not source.is_file():raise Problem('Quadro indisponível.',404)
                return self.send_file(source,'image/jpeg')
            if path.startswith('/api/gallery/preview/'):
                h=path.rsplit('/',1)[-1]
                if not re.fullmatch('[0-9a-f]{64}',h) or not (self.store.media/h).is_file():raise Problem('Mídia não encontrada.',404)
                from gallery_vision import safe_image_for_store
                protected=safe_image_for_store(self.store,h)
                folder=self.server.gallery.root/'protegidos/previews';folder.mkdir(parents=True,exist_ok=True)
                large='large=1' in self.path;cached=folder/(h+'-'+protected.stem+('-large' if large else '')+'.webp')
                if not cached.exists():
                    from PIL import Image,ImageOps
                    try:
                        import pillow_heif
                        pillow_heif.register_heif_opener()
                    except ImportError:pass
                    try:
                        with Image.open(protected) as im:
                            im=ImageOps.exif_transpose(im);im.thumbnail((1600,1600) if large else (160,160));im.convert('RGB').save(cached,'WEBP',quality=82)
                    except (OSError,ValueError):return self.send(b'<svg xmlns="http://www.w3.org/2000/svg" width="160" height="120"><rect width="160" height="120" fill="#e9eff2"/><text x="80" y="65" text-anchor="middle" fill="#718690">Sem pr\xc3\xa9via</text></svg>',mime='image/svg+xml')
                return self.send_file(cached,'image/webp')
            if path=='/':return self.send((ROOT/'web/repositorio.html').read_bytes(),mime='text/html; charset=utf-8')
            return super().do_GET()
        except Problem as error:return self.send({'error':str(error)},error.status)
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):pass
        except Exception as error:return self.send({'error':'Não foi possível gerar a prévia protegida: '+str(error)},500)

    def do_POST(self):
        if not urlparse(self.path).path.startswith('/api/gallery/'):return super().do_POST()
        try:
            self.check_local(True);length=int(self.headers.get('Content-Length','0'))
            if length>2*1024**2:raise Problem('Pedido muito grande.',413)
            req=json.loads(self.rfile.read(length) or b'{}');path=urlparse(self.path).path
            from gallery_visual_service import review,privacy
            methods={'/api/gallery/visual/review':lambda r:review(self.server.gallery,r),'/api/gallery/privacy':lambda r:privacy(self.server.gallery,r),'/api/gallery/reference':self.server.gallery.reference,'/api/gallery/classifier':self.server.gallery.classifier,'/api/gallery/jobs':self.server.gallery.start,'/api/gallery/cancel':self.server.gallery.cancel}
            if path not in methods:raise Problem('Recurso inexistente.',404)
            return self.send(methods[path](req))
        except Problem as error:return self.send({'error':str(error)},error.status)
        except (ValueError,KeyError) as error:return self.send({'error':str(error)},400)
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):pass
        except Exception as error:return self.send({'error':str(error)},500)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--data',type=Path,default=ROOT/'data');parser.add_argument('--port',type=int,default=8792);args=parser.parse_args()
    store=Store(args.data);server=ThreadingHTTPServer(('127.0.0.1',args.port),GalleryHandler)
    server.store=store;server.token=secrets.token_urlsafe(32);server.gallery=Gallery(store)
    print('Galeria: http://127.0.0.1:'+str(args.port),flush=True)
    try:server.serve_forever()
    finally:server.server_close()

if __name__=='__main__':main()
