"""Native Auth/RPC/Storage client. No credentials on disk; no navigation catalog writes."""
import base64
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from mission_exchange import require, encode, decode, digest, uid, identifier, unpack

MAX_REPOSITORY_BYTES=50*1024**2
BUCKET='tactile-missions-private'


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None


class MissionRepository:
    def __init__(self,root,store,staging):
        self.path=Path(root)/'mission-repository.json';self.store=store;self.staging=Path(staging)
        self.lock=threading.RLock();self.session=None;self.config={}
        if self.path.exists():self.config=self.validate_config(decode(self.path.read_bytes()))

    @staticmethod
    def validate_config(data):
        url=data.get('url','').rstrip('/');key=data.get('publishable_key','')
        require(isinstance(url,str) and re.fullmatch(r'https://[a-z0-9-]+\.supabase\.co',url), 'Use a URL HTTPS do projeto Supabase do Assistente de Campo.')
        require(isinstance(key,str) and len(key)<=4096,'Chave publicável inválida.')
        if key.startswith('eyJ'):
            try:claims=decode(base64.urlsafe_b64decode(key.split('.')[1]+'==='))
            except Exception:raise ValueError('Chave publicável inválida.') from None
            require(claims.get('role')=='anon','Use somente a chave publicável/anon, nunca service_role.')
        else:require(bool(re.fullmatch(r'sb_publishable_[A-Za-z0-9_-]+',key)), 'Use somente uma chave publicável; chaves secretas não são aceitas.')
        return dict(url=url,publishable_key=key)

    def configure(self,data):
        config=self.validate_config(data)
        with self.lock:
            self.config=config;self.session=None
            temp=self.path.with_suffix('.part');temp.write_bytes(encode(config));temp.replace(self.path)
        return self.status()

    def status(self):return {**self.config,'configured':bool(self.config),'authenticated':self.session is not None,'protocol':'tactile-repository-1'}

    def request(self,path,data=None,method='POST',auth=True,raw=False,limit=2*1024**2,download=False):
        require(bool(self.config),'Configure o repositório de missões do Assistente de Campo primeiro.')
        require(isinstance(path,str) and path.startswith('/') and not path.startswith('//') and '\\' not in path,'Caminho de repositório inválido.')
        headers={}
        if not download:headers['apikey']=self.config['publishable_key']
        if auth:
            require(self.session is not None,'Entre no repositório com uma conta autorizada.')
            headers['Authorization']='Bearer '+self.session['access_token']
        if data is not None:headers['Content-Type']='application/zip' if raw else 'application/json'
        if raw:headers['x-upsert']='false'
        req=urllib.request.Request(self.config['url']+path,data=data if raw else encode(data) if data is not None else None,headers=headers,method=method)
        try:
            with urllib.request.build_opener(NoRedirect()).open(req,timeout=45) as response:
                body=response.read(limit+1)
                require(len(body)<=limit,'Resposta do repositório excede o limite.')
                return body if download else decode(body) if body else {}
        except urllib.error.HTTPError as exc:
            if exc.code==401:self.session=None
            messages={401:'Sessão expirada ou credenciais inválidas. Entre novamente.',403:'Esta conta não tem autorização para esta operação.',404:'O repositório de missões ainda não está configurado neste projeto.',409:'Já existe um pacote ou reserva com esta identidade. Recarregue o catálogo.'}
            raise ValueError(messages.get(exc.code,f'O repositório recusou a operação (HTTP {exc.code}).')) from None
        except (urllib.error.URLError,TimeoutError,OSError):raise ValueError('Não foi possível acessar o repositório. Os pacotes locais permanecem disponíveis.') from None

    def login(self,data):
        require(isinstance(data.get('email'),str) and isinstance(data.get('password'),str) and len(data['email'])<=254 and 0<len(data['password'])<=4096,'Informe e-mail e senha.')
        with self.lock:
            self.session=None
            result=self.request('/auth/v1/token?grant_type=password',{'email':data['email'],'password':data['password']},auth=False)
            require(isinstance(result,dict) and isinstance(result.get('access_token'),str),'Resposta de autenticação inválida.')
            self.session={'access_token':result['access_token']}
        return {'authenticated':True}

    def logout(self):
        with self.lock:
            try:
                if self.session:self.request('/auth/v1/logout',{},limit=1024)
            finally:self.session=None
        return {'authenticated':False}

    def rpc(self,name,body):return self.request('/rest/v1/rpc/'+name,body)

    @staticmethod
    def release(value):
        require(isinstance(value,dict),'Entrada de catálogo inválida.')
        for key in ('package_id','project_id'):identifier(value.get(key))
        require(isinstance(value.get('title'),str) and 0<len(value['title'])<=160,'Título de pacote inválido.')
        require(type(value.get('bytes')) is int and 0<value['bytes']<=MAX_REPOSITORY_BYTES,'Pacote excede o limite do repositório (50 MiB).')
        require(type(value.get('mission_count')) is int and 0<value['mission_count']<=1000,'Quantidade de missões inválida.')
        require(isinstance(value.get('sha256'),str) and re.fullmatch('[a-f0-9]{64}',value['sha256']),'Hash de pacote inválido.')
        require(value.get('bucket')==BUCKET,'Bucket incompatível; use o domínio de missões.')
        require(isinstance(value.get('object_path'),str) and re.fullmatch(r'packages/[A-Za-z0-9_-]+/[A-Za-z0-9_-]+\.zip',value['object_path']),'Caminho de objeto inválido.')
        return value

    def catalog(self):
        with self.lock:
            data=self.rpc('list_tactile_packages',{})
            require(isinstance(data,list) and len(data)<=5000,'Catálogo inválido.')
            records=[self.release(v) for v in data]
            require(len({x['package_id'] for x in records})==len(records),'ID de pacote repetido no catálogo.')
            return records

    def download(self,key):
        with self.lock:
            item=next((r for r in self.catalog() if r['package_id']==key),None);require(item is not None,'Pacote não consta do catálogo autorizado.')
            signed=self.request('/storage/v1/object/sign/'+BUCKET+'/'+item['object_path'],{'expiresIn':120})
            path=signed.get('signedURL') if isinstance(signed,dict) else None
            require(isinstance(path,str) and path.startswith('/object/sign/'+BUCKET+'/'+item['object_path']+'?'),'URL de download fora do repositório.')
            raw=self.request('/storage/v1'+path,method='GET',auth=False,download=True,limit=MAX_REPOSITORY_BYTES)
            require(len(raw)==item['bytes'] and digest(raw)==item['sha256'],'Hash ou tamanho do download diverge do catálogo.')
            preview=self.store.import_bundle(raw)
            require(preview['package_id']==key and preview['project_id']==item['project_id'] and preview['mission_count']==item['mission_count'] and preview['title']==item['title'],'Pacote diverge do catálogo.')
            upload=uid();(self.staging/(upload+'.zip')).write_bytes(raw)
            return {**preview,'upload_id':upload}

    def publish(self,key):
        with self.lock:
            raw=self.store.bundle_bytes(key);self.store.import_bundle(raw,preview=True)
            item=self.store.detail('bundle',key)
            require(len(raw)<=MAX_REPOSITORY_BYTES,'Este pacote excede 50 MiB. Emita pacotes com menos missões para publicar.')
            manifest,_=unpack(raw)
            meta=dict(package_id=key,project_id=item['project_id'],title=item['title'],sha256=digest(raw),bytes=len(raw),mission_count=len(item['mission_ids']),module_version=manifest['module_version'])
            reserve=self.rpc('reserve_tactile_upload',{'p_release':meta})
            require(isinstance(reserve,dict),'Reserva inválida.')
            if reserve.get('status')=='already_published':return self.verify_receipt(reserve,meta,'already_published')
            require(reserve.get('status')=='reserved','Reserva não autorizada.');identifier(reserve.get('upload_id'))
            self.release({**meta,**reserve})
            require(all(reserve.get(k)==v for k,v in meta.items()),'Reserva diverge do pacote validado.')
            body={'p_upload_id':reserve['upload_id']}
            try:
                self.request('/storage/v1/object/'+BUCKET+'/'+reserve['object_path'],raw,raw=True)
                result=self.rpc('finalize_tactile_upload',body)
            except (ValueError, OSError):
                # A timeout can follow a successful upload; recover before abandoning.
                try:result=self.rpc('finalize_tactile_upload',body)
                except (ValueError,OSError):
                    try:self.rpc('abandon_tactile_upload',body)
                    except (ValueError,OSError):pass
                    raise ValueError('Envio não confirmado. O ZIP está preservado; tente novamente para recuperar a mesma publicação.') from None
            receipt=self.verify_receipt(result,meta,'finalized')
            # Only non-secret server receipts are persisted.
            with self.store.db() as db:
                item=self.store.get(db,key,'bundle');item['publication']=receipt;self.store.put(db,'bundle',item)
            return receipt

    @staticmethod
    def verify_receipt(result,meta,status):
        require(isinstance(result,dict) and result.get('status')==status and all(result.get(k)==meta[k] for k in ('package_id','sha256','bytes')),'O repositório não confirmou a publicação exata.')
        return {k:result[k] for k in ('status','package_id','sha256','bytes')}
