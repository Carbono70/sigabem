import fs from 'node:fs';
import path from 'node:path';
import http from 'node:http';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {execFileSync} from 'node:child_process';

const [run,sig,campo] = process.argv.slice(2).map(p=>path.resolve(p));
const here = path.dirname(fileURLToPath(import.meta.url));
const report = {cases:[],blockedRequests:[],mockedRequests:[],errors:[],scope:'Navegador novo, servidores 127.0.0.1, identidade fictícia; sem uso da nuvem'};
const servers=[]; let browser;
const artifacts=path.join(run,'artifacts');fs.mkdirSync(artifacts,{recursive:true});
async function check(name, page, fn) {
  try {await fn();report.cases.push({name,status:'APROVADO'});console.log('APROVADO',name);return true;}
  catch(e){const screenshot=name+'.png';if(page)await page.screenshot({path:path.join(run,screenshot),fullPage:true}).catch(()=>{});report.cases.push({name,status:'FALHOU',reason:e.message,screenshot});console.error('FALHOU',name,e.message);return false;}
}
function blocked(name,reason){report.cases.push({name,status:'BLOQUEADO',reason});}
async function serve(app){
  const dirs=['dist/client','.output/public','dist'].map(d=>path.join(app,d));
  const dir=dirs.find(d=>fs.existsSync(path.join(d,'_shell.html'))||fs.existsSync(path.join(d,'index.html')))||(fs.existsSync(path.join(app,'.output/server/index.mjs'))?path.join(app,'.output/public'):null);
  if(!dir)throw Error('Build estático ausente: '+app);
  const shell=fs.existsSync(path.join(dir,'_shell.html'))?'_shell.html':fs.existsSync(path.join(dir,'index.html'))?'index.html':null;
  const ssr=shell?null:(await import(pathToFileURL(path.join(app,'.output/server/index.mjs')))).default;
  const types={'.html':'text/html','.js':'text/javascript','.css':'text/css','.json':'application/json','.svg':'image/svg+xml','.png':'image/png','.ttf':'font/ttf','.woff2':'font/woff2','.webmanifest':'application/manifest+json'};
  const server=http.createServer(async(req,res)=>{
    if(!['GET','HEAD'].includes(req.method)){res.writeHead(405);return res.end();}
    let name;try{name=decodeURIComponent(new URL(req.url,'http://localhost').pathname);}catch{res.writeHead(400);return res.end();}
    let file=path.resolve(dir,'.'+name);
    if(!file.startsWith(dir+path.sep)&&file!==dir){res.writeHead(403);return res.end();}
    if(!path.extname(name)){
      if(shell)file=path.join(dir,shell);
      else try{const response=await ssr.fetch(new Request('http://127.0.0.1:'+server.address().port+req.url,{method:req.method,headers:req.headers}),{},{waitUntil:p=>p.catch(()=>{})});res.writeHead(response.status,{...Object.fromEntries(response.headers),'Content-Security-Policy':"connect-src 'self' https://homologador.invalid; frame-src 'none'; object-src 'none'"});res.end(Buffer.from(await response.arrayBuffer()));return;}catch(e){res.writeHead(500);res.end('HOMOLOGADOR: falha SSR '+e.message);return;}
    }
    if(!fs.existsSync(file)||!fs.statSync(file).isFile()){res.writeHead(404);return res.end();}
    res.writeHead(200,{'Content-Type':types[path.extname(file)]||'application/octet-stream','Cache-Control':'no-store','Content-Security-Policy':"connect-src 'self' https://homologador.invalid; frame-src 'none'; object-src 'none'"});
    if(req.method==='HEAD')res.end();else fs.createReadStream(file).pipe(res);
  });
  await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(0,'127.0.0.1',resolve);});servers.push(server);
  return 'http://127.0.0.1:'+server.address().port;
}
const user={id:'11111111-1111-4111-8111-111111111111',email:'homologador@example.invalid',aud:'authenticated',role:'authenticated',email_confirmed_at:'2026-01-01T00:00:00Z',app_metadata:{provider:'email'},user_metadata:{},created_at:'2026-01-01T00:00:00Z'};
async function context(base, serviceWorkers='block'){
  const ctx=await browser.newContext({viewport:{width:390,height:844},acceptDownloads:true,serviceWorkers});
  await ctx.route('**/*',async route=>{
    const request=route.request(),url=new URL(request.url());
    if(url.origin===base&&['GET','HEAD'].includes(request.method()))return route.continue();
    if(url.origin==='https://homologador.invalid'){
      let body;
      if(url.pathname==='/auth/v1/token')body={access_token:'homologador-ficticio-token',token_type:'bearer',expires_in:3600,refresh_token:'homologador-ficticio-refresh',user};
      else if(url.pathname==='/auth/v1/user')body=user;
      else if(url.pathname==='/rest/v1/rpc/can_read_distribution')body=true;
      else if(url.pathname==='/rest/v1/distribution_releases')body=[];
      else {report.blockedRequests.push({method:request.method(),url:url.origin+url.pathname});return route.abort();}
      report.mockedRequests.push({method:request.method(),path:url.pathname});
      return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(body),headers:{'Access-Control-Allow-Origin':base}});
    }
    report.blockedRequests.push({method:request.method(),url:url.origin+url.pathname});return route.abort();
  });
  if(ctx.routeWebSocket)await ctx.routeWebSocket('**/*',ws=>ws.close());
  ctx.on('page',p=>{p.setDefaultTimeout(15000);p.on('pageerror',e=>report.errors.push(e.message));});
  return ctx;
}
async function sigabem(){
  const expected=['sigabem-importar-bundle','sigabem-rejeitar-invalido','sigabem-acesso-simulado','sigabem-trajeto-anotar-exportar','sigabem-persistencia','sigabem-refluxo-320'];
  let ctx;
  try{
    const bundle=JSON.parse(fs.readFileSync(path.join(artifacts,'bundle.json'),'utf8'));
    const base=await serve(sig);ctx=await context(base);const p=await ctx.newPage();
    await ctx.tracing.start({screenshots:true,snapshots:true});
    const imported=await check(expected[0],p,async()=>{await p.goto(base+'/mapa');await p.locator('input[type=file]').setInputFiles(bundle.path);await p.getByText(/Mapa versão .* ativado/).waitFor();await p.getByRole('button',{name:'Verificar integridade',exact:true}).click();await p.getByText(/Integridade conferida/).waitFor();});
    if(!imported)throw Error('Importação necessária para os próximos cenários falhou');
    await check(expected[1],p,async()=>{await p.locator('input[type=file]').setInputFiles({name:'invalido.json',mimeType:'application/json',buffer:Buffer.from('{}')});await p.getByRole('alert').waitFor();await p.getByRole('link',{name:'Usar este mapa',exact:true}).waitFor();});
    const logged=await check(expected[2],p,async()=>{
      await p.getByLabel('E-mail',{exact:true}).fill(user.email);await p.getByLabel('Senha',{exact:true}).fill('senha-ficticia-123');await p.getByRole('button',{name:'Entrar no repositório',exact:true}).click();
      await p.getByRole('link',{name:'Preferências',exact:true}).click();await p.getByLabel('Ativar modo anotado',{exact:true}).click();await p.waitForFunction(()=>[...document.querySelectorAll('label')].some(l=>l.textContent.includes('Ativar modo anotado')&&l.querySelector('input')?.checked));
      await p.getByRole('radio',{name:/Meu leitor de tela/}).check();
    });
    if(!logged)throw Error('Autorização simulada necessária para anotações falhou');
    await check(expected[3],p,async()=>{
      await p.getByRole('link',{name:/Mapa/}).first().click();await p.getByRole('link',{name:'Usar este mapa',exact:true}).click();
      await p.getByLabel('Origem',{exact:true}).selectOption('A');await p.getByLabel('Destino',{exact:true}).selectOption('B');
      await p.getByRole('link',{name:/Seguir com/}).click();await p.getByRole('button',{name:'Iniciar teste da interface',exact:true}).click();
      await p.getByRole('button',{name:'Anotar este trecho',exact:true}).click();
      await p.locator('input[type=radio][name=category]').first().check();await p.getByLabel('Descrição (obrigatória)',{exact:true}).fill('HOMOLOGADOR: anotação fictícia do percurso');
      await p.getByRole('button',{name:/Salvar anotação/}).click();await p.getByRole('heading',{name:'Editar anotação',exact:true}).waitFor();assert.equal(await p.getByLabel('Descrição (obrigatória)',{exact:true}).inputValue(),'HOMOLOGADOR: anotação fictícia do percurso');
      await p.getByRole('button',{name:'Voltar ao percurso',exact:true}).click();
      for(let i=0;i<100;i++){
        if(await p.getByRole('heading',{name:'Você confirmou a chegada',exact:true}).count())break;
        await p.getByRole('button',{name:/^Cheguei\.|^Cheguei ao destino$|^Continuar instruções/}).click();
      }
      await p.getByRole('heading',{name:'Você confirmou a chegada',exact:true}).waitFor();await p.getByRole('button',{name:'Finalizar trajeto',exact:true}).click();
      await p.getByRole('link',{name:'Preferências',exact:true}).click();await p.getByRole('link',{name:'Minhas anotações',exact:true}).click();
      await p.getByLabel('Selecionar todas',{exact:true}).check();await p.getByRole('button',{name:'Preparar arquivo',exact:true}).click();
      const dl=p.waitForEvent('download');await p.getByRole('link',{name:'Baixar arquivo',exact:true}).click();const download=await dl;const file=path.join(artifacts,'anotacoes-sigabem.zip');await download.saveAs(file);
      const require=createRequire(path.join(sig,'package.json'));const {unzipSync,strFromU8}=require('fflate');const files=unzipSync(fs.readFileSync(file));
      assert(files['review.json']);assert(files['integridade.json']);
      const review=JSON.parse(strFromU8(files['review.json']));const serialized=JSON.stringify(review);
      assert(serialized.includes('HOMOLOGADOR: anotação fictícia do percurso'));assert(serialized.includes(bundle.manifest.package_id));assert(!serialized.includes(user.id));
      const {createHash}=await import('node:crypto');const integrity=JSON.parse(strFromU8(files['integridade.json']));
      assert.equal(integrity.schema_version,1);
      assert.equal(integrity.files.length,Object.keys(files).length-1);
      for(const entry of integrity.files){assert(files[entry.path]);assert.equal(files[entry.path].length,entry.bytes);assert.equal(createHash('sha256').update(files[entry.path]).digest('hex'),entry.sha256);}
      fs.writeFileSync(path.join(artifacts,'review-export.json'),JSON.stringify(review,null,2));
      fs.writeFileSync(path.join(artifacts,'review-integrity.json'),JSON.stringify(integrity,null,2));
      assert(Object.keys(files).length>=3);
      await p.screenshot({path:path.join(run,'sigabem-anotacoes.png'),fullPage:true});
    });
    await check(expected[4],p,async()=>{await p.goto(base+'/anotacoes');await p.reload();await p.locator('li').filter({hasText:'HOMOLOGADOR: anotação fictícia do percurso'}).waitFor();});
    await check(expected[5],p,async()=>{await p.setViewportSize({width:320,height:844});const size=await p.evaluate(()=>({width:innerWidth,scroll:document.documentElement.scrollWidth}));assert(size.scroll<=size.width+1,JSON.stringify(size));});
    await ctx.tracing.stop({path:path.join(run,'sigabem-trace.zip')});
  }catch(e){for(const name of expected)if(!report.cases.some(c=>c.name===name))blocked(name,e.message);}
  finally{await ctx?.close();}
}
async function field(){
  const expected=['campo-importar-missao','campo-reimportacao-invalida','campo-coletar-corrigir-exportar','campo-persistencia'];let ctx;
  try{
    const fixture=path.join(artifacts,'missao-campo.zip');execFileSync('node',[path.join(here,'contracts.cjs'),'mission',campo,fixture],{encoding:'utf8'});
    const base=await serve(campo);ctx=await context(base);const p=await ctx.newPage();await ctx.tracing.start({screenshots:true,snapshots:true});
    if(!await check(expected[0],p,async()=>{await p.goto(base);await p.getByLabel('Arquivo do pacote de missões',{exact:true}).setInputFiles(fixture);await p.getByRole('heading',{name:'Minhas missões',exact:true}).waitFor();}))throw Error('Importação de missão falhou');
    await check(expected[1],p,async()=>{await p.getByLabel('Arquivo do pacote de missões',{exact:true}).setInputFiles(fixture);await p.getByText(/0 nova\(s\), 1 já existente/).waitFor();await p.getByLabel('Arquivo do pacote de missões',{exact:true}).setInputFiles({name:'invalido.zip',mimeType:'application/zip',buffer:Buffer.from('invalido')});await p.getByRole('alert').filter({hasText:'Pacote não importado'}).waitFor();assert.equal(await p.getByRole('heading',{name:'Missão fictícia de homologação',exact:true}).count(),1);});
    await check(expected[2],p,async()=>{
      await p.getByRole('link',{name:'Abrir missão',exact:false}).click();
      await p.getByRole('group',{name:'O caminho existe no local?',exact:true}).getByRole('button',{name:'Não sei',exact:true}).click();
      await p.getByRole('group',{name:'Quanto do segmento você percorreu?',exact:true}).getByRole('button',{name:'Parte',exact:true}).click();
      await p.getByLabel(/^Observação \(opcional\)/).fill('HOMOLOGADOR: observação original');await p.getByRole('button',{name:'Finalizar segmento',exact:true}).click();
      await p.getByRole('button',{name:/Corrigir \(cria novo registro/}).click();await p.getByLabel(/^Observação \(opcional\)/).fill('HOMOLOGADOR: observação corrigida');await p.getByRole('button',{name:'Finalizar segmento',exact:true}).click();
      await p.getByText('Nota: HOMOLOGADOR: observação corrigida',{exact:true}).waitFor();
      await p.getByRole('link',{name:'Arquivos',exact:true}).click();const dl=p.waitForEvent('download');await p.getByRole('button',{name:'Salvar arquivo de resultados',exact:true}).click();const d=await dl;const file=path.join(artifacts,'resultados-campo.zip');await d.saveAs(file);
      const validation=execFileSync('node',[path.join(here,'contracts.cjs'),'results',campo,file],{encoding:'utf8'});fs.writeFileSync(path.join(artifacts,'campo-export-validation.json'),validation);
      await p.screenshot({path:path.join(run,'campo-resultados.png'),fullPage:true});
    });
    await check(expected[3],p,async()=>{await p.goto(base+'/arquivos');await p.reload();await p.getByRole('button',{name:'Salvar arquivo de resultados',exact:true}).waitFor();assert.equal(await p.getByRole('button',{name:'Salvar arquivo de resultados',exact:true}).isDisabled(),false);});
    await ctx.tracing.stop({path:path.join(run,'campo-trace.zip')});
  }catch(e){for(const name of expected)if(!report.cases.some(c=>c.name===name))blocked(name,e.message);}
  finally{await ctx?.close();}
}
async function offline(){
  let ctx;
  try{
    const base=await serve(sig);ctx=await context(base,'allow');const p=await ctx.newPage();
    await check('sigabem-offline-reabrir-mapa-e-ajuda',p,async()=>{
      const bundle=JSON.parse(fs.readFileSync(path.join(artifacts,'bundle.json'),'utf8'));
      await p.goto(base+'/mapa');await p.locator('input[type=file]').setInputFiles(bundle.path);await p.getByText(/Mapa versão .* ativado/).waitFor();
      await p.waitForFunction(()=>!!navigator.serviceWorker.controller,{},{timeout:30000});
      await ctx.setOffline(true);await p.reload();await p.getByRole('link',{name:'Usar este mapa',exact:true}).waitFor();
      await p.goto(base+'/ajuda');await p.getByRole('heading',{level:1}).waitFor();assert((await p.locator('main').innerText()).length>50);
    });
  }catch(e){blocked('sigabem-offline-infraestrutura',e.message);}finally{await ctx?.close();}
  await check('campo-worker-no-diretorio-publico',null,()=>{
    const dir=path.join(campo,'.output/public');assert(fs.existsSync(path.join(dir,'sw.js')),'Worker ausente em .output/public: configuração gera dist/client, mas o build publica .output/public. Offline não homologado.');
  });
}
try{
  let playwright;
  try{playwright=createRequire(path.join(here,'runtime/package.json'))('playwright');}catch{
    const cached=path.join(process.env.USERPROFILE||process.env.HOME,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright/index.mjs');
    playwright=await import(pathToFileURL(cached));
  }
  // A refusing proxy also fences service workers and browser background traffic.
  const proxy=http.createServer((req,res)=>{res.writeHead(403);res.end('HOMOLOGADOR: rede externa bloqueada');});
  proxy.on('connect',(req,socket)=>{socket.end('HTTP/1.1 403 Forbidden\r\n\r\n');});
  await new Promise(resolve=>proxy.listen(0,'127.0.0.1',resolve));servers.push(proxy);
  browser=await playwright.chromium.launch({channel:'msedge',headless:true,proxy:{server:'http://127.0.0.1:'+proxy.address().port,bypass:'127.0.0.1,localhost'},args:['--disable-background-networking','--disable-component-update','--disable-sync','--no-first-run']});
  await sigabem();await field();await offline();
  await check('navegador-sem-erros-runtime',null,()=>assert.deepEqual(report.errors,[]));
}catch(e){blocked('infraestrutura-navegador',e.stack);}
finally{
  await browser?.close();for(const server of servers)await new Promise(resolve=>server.close(resolve));
  fs.writeFileSync(path.join(run,'browser.json'),JSON.stringify(report,null,2));
  process.exitCode=report.cases.every(c=>c.status==='APROVADO')?0:1;
}
