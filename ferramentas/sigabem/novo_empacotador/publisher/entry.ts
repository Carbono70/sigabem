import {createClient} from '@supabase/supabase-js';
import {parsePackageFile,sha256Hex} from '../../campus_app/homologacao-novo-empacotador/src/lib/package/importer';
import {canPublish,publishBundle,releaseRequest} from '../../campus_app/homologacao-novo-empacotador/src/lib/publisher-api';
import {DISTRIBUTION_CLOUD_URL,DISTRIBUTION_PUBLISHABLE_KEY} from './production-config';

// This separate page uses the existing repository. Homologation stays inert.
// Credentials/tokens are neither sent to the local server nor persisted.
const client=createClient(DISTRIBUTION_CLOUD_URL,DISTRIBUTION_PUBLISHABLE_KEY,{auth:{persistSession:false,autoRefreshToken:false,detectSessionInUrl:false}});
const $=<T extends HTMLElement>(id:string)=>document.getElementById(id) as T;
const message=(text:string)=>{$('publisherMessage').textContent=text};
const key=new URLSearchParams(location.search).get('release_key')||'';
let record:any=null,token:string|null=null,busy=false,receipt:any=null,controller:AbortController|null=null;
const login=$<HTMLFormElement>('publisherLogin'),send=$<HTMLButtonElement>('publisherSend');
async function local(path:string){const response=await fetch(path);const value=await response.json();if(!response.ok)throw Error(value.error||'Não foi possível conferir o aceite local.');return value}
async function approved(){
 if(!/^[a-f0-9]{64}$/.test(key))throw Error('Abra esta página a partir de um arquivo aprovado na bancada.');
 const status=await local('/api/release-candidates/'+key+'/status');
 if(!status.approval_effective)throw Error('O ZIP não tem aceite vigente. Volte à bancada e conclua a homologação.');
 const value=await local('/api/release-candidates/'+key);
 if(value.release.archive_sha256!==status.archive_sha256)throw Error('O arquivo difere do aceite.');
 return value;
}
async function load(){try{record=await approved();$('publisherIdentity').textContent=`${record.release.manifest.package_id} · versão ${record.release.manifest.package_version} · ${record.release.archive_bytes} bytes · SHA-256 ${record.release.archive_sha256}. Requer SigaBem ${record.release.manifest.compatibility?.min_app_version||'compatível'}.`;login.hidden=false;message('Entre com uma conta autorizada a publicar no repositório. Nenhum arquivo foi enviado.')}catch(e){message((e as Error).message)}}
login.onsubmit=async event=>{event.preventDefault();if(busy)return;busy=true;$<HTMLButtonElement>('publisherLoginButton').disabled=true;try{
 record=await approved();const password=$<HTMLInputElement>('publisherPassword');
 const credentials={email:$<HTMLInputElement>('publisherEmail').value.trim(),password:password.value};password.value='';
 const {data,error}=await client.auth.signInWithPassword(credentials);credentials.password='';if(error)throw Error(error.message);
 const access=data.session?.access_token;if(!access||!await canPublish(access))throw Error('Esta conta não está autorizada a publicar mapas.');
 token=access;send.disabled=false;message('Conta autorizada. Confira a identidade e escolha Publicar este ZIP para iniciar o envio.');
}catch(e){token=null;send.disabled=true;message((e as Error).message)}finally{busy=false;$<HTMLButtonElement>('publisherLoginButton').disabled=false}};
send.onclick=async()=>{if(busy||!token)return;busy=true;send.disabled=true;controller=new AbortController();$<HTMLButtonElement>('publisherCancel').disabled=false;
 try{
  record=await approved();const response=await fetch('/api/release-candidates/'+key+'/archive');if(!response.ok)throw Error('Não foi possível ler os bytes aprovados.');
  const bytes=new Uint8Array(await response.arrayBuffer()),hash=await sha256Hex(bytes);
  if(hash!==record.release.archive_sha256||bytes.length!==record.release.archive_bytes)throw Error('O ZIP difere do arquivo aprovado.');
  const parsed=await parsePackageFile('approved.zip',bytes);if(parsed.mediaError)throw Error(parsed.mediaError);
  const request=releaseRequest(parsed,hash,bytes.length);await approved();
  const result=await publishBundle(new Blob([bytes]),request,token,{signal:controller.signal,onProgress:sent=>message(`Enviando ${sent} de ${bytes.length} bytes…`),onPhase:phase=>message(({reserving:'Reservando esta versão no repositório…',uploading:'Enviando o ZIP aprovado…',finalizing:'Aguardando confirmação do repositório…'} as Record<string,string>)[phase]||'Conferindo envio…')});
  if(!['finalized','already_published'].includes(result.status)||!result.release_sequence)throw Error('O repositório ainda não confirmou a publicação.');
  receipt={format:'sigabem.publisher-receipt/1',release_key:key,archive_sha256:hash,archive_bytes:bytes.length,package_id:request.package_id,package_version:request.package_version,status:result.status,release_sequence:result.release_sequence,confirmed_at:new Date().toISOString(),confirmation_source:'authenticated_repository_response'};
  $('publisherReceipt').textContent=JSON.stringify(receipt,null,2);$<HTMLButtonElement>('publisherDownloadReceipt').disabled=false;
  message(result.status==='already_published'?`O repositório confirmou que estes mesmos bytes já estavam publicados, sequência ${result.release_sequence}.`:`Publicação confirmada pelo repositório, sequência ${result.release_sequence}.`);
 }catch(e){message((e as Error).message)}finally{busy=false;controller=null;$<HTMLButtonElement>('publisherCancel').disabled=true;send.disabled=!token}
};
$('publisherCancel').onclick=()=>controller?.abort();
$('publisherLogout').onclick=async()=>{if(busy)return;token=null;send.disabled=true;await client.auth.signOut({scope:'local'});message('Sessão encerrada. Nenhuma credencial foi guardada pelo empacotador.')};
$('publisherDownloadReceipt').onclick=()=>{if(!receipt)return;const url=URL.createObjectURL(new Blob([JSON.stringify(receipt,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='recibo-'+key+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};
void load();
