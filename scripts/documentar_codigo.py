"""Gera referência estática do código próprio sem importar aplicativos ou abrir bancos.

Uso na raiz: runtime/python/python.exe scripts/documentar_codigo.py
A etapa TypeScript usa apenas o compilador já incluído na instalação.
"""
from __future__ import annotations
import ast
import collections
import hashlib
import html
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'dados/documentacao/sistema'
CODE = {'.py', '.js', '.mjs', '.cjs', '.ts', '.tsx', '.jsx', '.html', '.css', '.ps1', '.cmd', '.sql'}
SKIP = {'node_modules', 'vendor', '__pycache__', '.git', '.agents', '.codex', 'models', 'assets',
        'data', 'workspace', 'runs', 'build', 'qa', 'profile-proof', 'verification', 'test-results',
        'playwright-report', 'coverage', 'fixtures', 'fixtures-local-v2', 'fixtures-20261106',
        'fixtures-local', 'output', 'uploads', 'references', '.output', '.tanstack', '.wrangler', '.cache', 'generated'}
STYLE = """body{font:17px/1.6 system-ui,sans-serif;color:#172c3b;background:#f7f9fb;margin:0}main{max-width:1120px;margin:auto;padding:32px}a{color:#075f9d}h1,h2,h3{line-height:1.25;scroll-margin-top:12px}h1{font-size:2rem}h2{border-top:1px solid #c6d7e2;padding-top:24px;margin-top:40px}table{border-collapse:collapse;width:100%;font-size:.92rem}td,th{border:1px solid #ccd9e2;padding:8px;text-align:left;vertical-align:top}code{background:#e9eff4;padding:1px 4px;overflow-wrap:anywhere}pre{background:#e9eff4;padding:16px;overflow:auto;font-size:13px;line-height:1.5}pre code{padding:0;overflow-wrap:normal}.line{display:block;white-space:pre}.line:target{background:#ffe598}.ln{display:inline-block;min-width:5em;color:#516b7a;text-decoration:none;user-select:none}details{border:1px solid #c6d7e2;padding:12px;margin:12px 0}summary{cursor:pointer;font-weight:600}.meta{color:#526877}nav{padding:12px;background:#e9eff4}blockquote{border-left:4px solid #608aa5;margin-left:0;padding-left:20px} @media print{body{background:white}main{max-width:none;padding:0}pre{white-space:pre-wrap}.line{white-space:pre-wrap}a{color:inherit}details{break-inside:avoid}}"""

def esc(x): return html.escape(str(x), quote=True)
def slug(path): return hashlib.sha256(path.encode()).hexdigest()[:20]
def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8', newline='\n')
def page(title, body, nav='index.html'):
    return '<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+esc(title)+'</title><style>'+STYLE+'</style><main><nav><a href="'+nav+'">Documentação do SigaBem</a></nav><h1>'+esc(title)+'</h1>'+body+'</main></html>'

def group(path):
    if '/homologador/sources/' in path: return 'Cópias de referência do Homologador'
    if '/homologacao-novo-empacotador/' in path: return 'Aplicativo de homologação do novo empacotador'
    if '/frontend-validation/' in path: return 'Aplicativo SigaBem de validação'
    if '/field_assistant/' in path: return 'Assistente de campo e interoperabilidade'
    if '/novo_empacotador/' in path: return 'Novo empacotador'
    if '/preparador/' in path: return 'Empacotador tradicional'
    if '/campus_app/' in path: return 'Compiladores e geradores do aplicativo'
    if '/video_tatil/' in path: return 'Vistoria e missões'
    if '/homologador/' in path: return 'Homologador'
    if '/hub/' in path: return 'Hub'
    if '/gemeo-digital-demo/' in path: return 'Gêmeo digital'
    if '/revisor/' in path: return 'Revisor de anotações'
    if path.startswith('ferramentas/artista/'): return 'Artista'
    if '/gallery' in path or '/repositorio' in path or '/media_' in path or '/transcription' in path: return 'Galeria e acervo'
    if path.startswith('ferramentas/sigabem/'): return 'Editor e domínios do mapa'
    return 'Instalação e manutenção'

def inventory():
    paths=[]
    for base in (ROOT/'ferramentas/sigabem', ROOT/'ferramentas/artista'):
        for directory, dirs, files in os.walk(base, followlinks=False):
            dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.startswith(('.venv', '.pnpm', '.vite', 'fixtures', '.browser')) and not (Path(directory)/d).is_junction() and not (Path(directory)/d).is_symlink())
            for filename in sorted(files):
                p=Path(directory)/filename
                if (p.suffix.lower() in CODE or filename.endswith('.schema.json') or filename in ('package.json','tsconfig.json','requirements.txt')) and not filename.endswith(('.min.js','.d.ts')) and filename not in ('proj4.js','polygon-clipping.js'):
                    # Compiled React bundles are not maintained sources. Handwritten dist is retained.
                    relative=p.relative_to(ROOT).as_posix()
                    if relative.endswith('/novo_empacotador/web/publisher/publisher.js'): continue
                    if '/dist/' in relative and not any(x in relative for x in ('/hub/dist/', '/preparador/dist/', '/gemeo-digital-demo/dist/')): continue
                    paths.append(p)
    paths += [p for p in ROOT.iterdir() if p.is_file() and p.suffix.lower() in CODE]
    paths += sorted((ROOT/'scripts').glob('*.py'))+sorted((ROOT/'scripts').glob('*.cjs'))
    return sorted(set(paths))

def dotted(node):
    if isinstance(node,ast.Name): return node.id
    if isinstance(node,ast.Attribute): return dotted(node.value)+'.'+node.attr
    return ast.unparse(node)

def python_info(text):
    tree=ast.parse(text)
    info={'doc':ast.get_docstring(tree) or '', 'symbols':[], 'imports':[], 'routes':[], 'sql':[], 'cli':[]}
    for node in ast.walk(tree):
        if isinstance(node,(ast.Import,ast.ImportFrom)):
            info['imports'].append({'line':node.lineno,'text':ast.unparse(node)})
        if isinstance(node,ast.Constant) and isinstance(node.value,str):
            if re.search(r'\b(CREATE TABLE|CREATE VIEW|INSERT INTO|UPDATE\s+\w+\s+SET|SELECT\s+.+?\s+FROM|DELETE FROM)\b',node.value,re.I|re.S):
                info['sql'].append({'line':node.lineno,'text':node.value})
        if isinstance(node,ast.Call) and dotted(node.func).endswith('add_argument'):
            info['cli'].append({'line':node.lineno,'text':ast.unparse(node)})
        if isinstance(node,ast.Compare) and any(isinstance(x,ast.Constant) and isinstance(x.value,str) and x.value.startswith(('/api/','/gemeo','/docs/')) for x in ast.walk(node)):
            info['routes'].append({'line':node.lineno,'text':ast.unparse(node)})
    def visit(nodes, prefix=''):
        for node in nodes:
            if isinstance(node,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
                name=prefix+node.name
                sig=('class '+node.name+'('+', '.join(ast.unparse(x) for x in node.bases)+')') if isinstance(node,ast.ClassDef) else ('async ' if isinstance(node,ast.AsyncFunctionDef) else '')+'def '+node.name+'('+ast.unparse(node.args)+')'+(' -> '+ast.unparse(node.returns) if node.returns else '')
                own=[]
                def collect(n):
                    own.append(n)
                    for child in ast.iter_child_nodes(n):
                        if isinstance(child,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)): continue
                        collect(child)
                for child in node.body: collect(child)
                calls=sorted({dotted(x.func) for x in own if isinstance(x,ast.Call)})
                returns=sorted({ast.unparse(x.value) if x.value else 'None' for x in own if isinstance(x,ast.Return)})
                raises=sorted({ast.unparse(x.exc) if x.exc else 'relança a exceção atual' for x in own if isinstance(x,ast.Raise)})
                guards=[{'line':x.lineno,'text':ast.unparse(x.test)} for x in own if isinstance(x,(ast.If,ast.While,ast.Assert))]
                info['symbols'].append({'name':name,'kind':'class' if isinstance(node,ast.ClassDef) else 'function','line':node.lineno,'end':node.end_lineno,'signature':sig,'doc':ast.get_docstring(node) or '', 'calls':calls,'returns':returns,'raises':raises,'guards':guards})
                visit(node.body,name+'.')
            else:
                for child in ast.iter_child_nodes(node):
                    if isinstance(child,ast.stmt): visit([child],prefix)
    visit(tree.body)
    return info

def markdown_html(text):
    # Conservative local Markdown renderer; no JavaScript, raw HTML or external assets.
    lines=text.splitlines();out=[];paragraph=[];code=[];fenced=False;table=[];listing=False
    def inline(s):
        s=esc(s)
        s=re.sub(r'`([^`]+)`',r'<code>\1</code>',s)
        s=re.sub(r'\*\*([^*]+)\*\*',r'<strong>\1</strong>',s)
        s=re.sub(r'\[([^\]]+)\]\(([^)]+)\)',lambda m:'<a href="'+m[2].replace('.md','.html')+'">'+m[1]+'</a>',s)
        return s
    def flush():
        nonlocal listing
        if paragraph: out.append('<p>'+inline(' '.join(paragraph))+'</p>');paragraph.clear()
        if listing:out.append('</ul>');listing=False
        if table:
            rows=[r for r in table if not re.fullmatch(r'[\s|:\-]+',r)]
            out.append('<table>'+''.join('<tr>'+''.join(('<th>' if i==0 else '<td>')+inline(c.strip())+('</th>' if i==0 else '</td>') for c in row.strip('|').split('|'))+'</tr>' for i,row in enumerate(rows))+'</table>');table.clear()
    for line in lines:
        if line.startswith('```'):
            if fenced:out.append('<pre><code>'+esc('\n'.join(code))+'</code></pre>');code=[];fenced=False
            else:flush();fenced=True
            continue
        if fenced:code.append(line);continue
        if line.startswith('|'):flush() if paragraph or listing else None;table.append(line);continue
        if not line.strip():flush();continue
        heading=re.match(r'^(#{1,6}) (.*)',line)
        if heading:flush();n=len(heading[1]);out.append(f'<h{n}>'+inline(heading[2])+f'</h{n}>');continue
        if re.match(r'^(- |\d+\. )',line):
            if paragraph or table:flush()
            if not listing:out.append('<ul>');listing=True
            out.append('<li>'+inline(re.sub(r'^(- |\d+\. )','',line))+'</li>');continue
        if listing:flush()
        paragraph.append(line)
    flush()
    return '\n'.join(out)

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    paths=inventory(); rows=[]
    for path in paths:
        raw=path.read_bytes();text=raw.decode('utf-8-sig',errors='replace');rel=path.relative_to(ROOT).as_posix()
        row={'path':rel,'group':group(rel),'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),'lines':len(text.splitlines()),'id':slug(rel),'language':path.suffix[1:], 'role':'teste ou experimento' if re.search(r'(^|/)(tests?|experiments)(/|_)|(^|/)(test[_-]|qa[-_])|\.test\.',rel) else 'implementação'}
        if path.suffix=='.py':
            try:row.update(python_info(text))
            except SyntaxError as error:row['parse_error']=str(error)
        rows.append(row)
    write(OUT/'inventario.json',json.dumps(rows,ensure_ascii=False,indent=2))
    node=ROOT/'runtime/node/node.exe'; ts=ROOT/'ferramentas/sigabem/campus_app/frontend-validation/node_modules/typescript/lib/typescript.js'
    if not node.exists() or not ts.exists():raise RuntimeError('Node ou TypeScript local ausente; referência JavaScript incompleta')
    subprocess.run([str(node),str(ROOT/'scripts/documentar_javascript.cjs'),str(OUT/'inventario.json'),str(ts),str(ROOT)],check=True)
    rows=json.loads((OUT/'inventario.json').read_text(encoding='utf-8'))
    expected_code_names={r['id']+'.html' for r in rows}
    code_root=(OUT/'codigo').resolve()
    for old in code_root.glob('*.html') if code_root.is_dir() else []:
        if re.fullmatch(r'[a-f0-9]{20}\.html',old.name) and old.name not in expected_code_names and old.resolve().is_relative_to(code_root):
            old.unlink()
    buckets=collections.defaultdict(list)
    for row in rows:buckets[row['group']].append(row)
    api=[]
    for row in rows:
        path=ROOT/row['path'];text=path.read_text(encoding='utf-8-sig',errors='replace');rid=row['id']
        body='<p class="meta">'+esc(row['path'])+' · '+str(row['lines'])+' linhas · '+esc(row['group'])+' · '+esc(row['role'])+'</p><p>SHA-256 <code>'+row['sha256']+'</code></p>'
        body+='<p><a href="../referencia.html">Índice por ferramenta</a> · <a href="#codigo">Código integral</a></p>'
        if row.get('doc'):body+='<h2>Descrição registrada no módulo</h2><pre>'+esc(row['doc'])+'</pre>'
        if row.get('parse_error'):body+='<p>Falha de análise sintática: '+esc(row['parse_error'])+'</p>'
        if row.get('symbols'):
            body+='<h2>Mapa de símbolos</h2><p>Assinaturas e fatos extraídos da sintaxe. Chamadas são referências lexicais e não comprovam execução nem resolução dinâmica. Retornos e condições preservam expressões do código; o significado funcional está nos capítulos da ferramenta.</p><table><tr><th>Símbolo</th><th>Linha</th><th>Assinatura</th></tr>'
            for s in row['symbols']:body+='<tr><td><a href="#s-'+str(s['line'])+'">'+esc(s['name'])+'</a></td><td><a href="#L'+str(s['line'])+'">'+str(s['line'])+'</a></td><td><code>'+esc(s['signature'])+'</code></td></tr>'
            body+='</table>'
        for label,key in [('Dependências declaradas','imports'),('Condições de despacho HTTP','routes'),('Argumentos de linha de comando','cli'),('Expressões SQL','sql')]:
            if row.get(key):
                body+='<h2>'+label+'</h2>'
                for item in row[key]:body+='<p><a href="#L'+str(item['line'])+'">Linha '+str(item['line'])+'</a></p><pre>'+esc(item['text'])+'</pre>'
        if row.get('routes'):api.append({'path':row['path'],'routes':row['routes']})
        for s in row.get('symbols',[]):
            body+='<details id="s-'+str(s['line'])+'"><summary>'+esc(s['name'])+' · linhas '+str(s['line'])+' a '+str(s['end'])+'</summary><pre>'+esc(s['signature'])+'</pre>'
            if s.get('doc'):body+='<h3>Documentação no código</h3><pre>'+esc(s['doc'])+'</pre>'
            for title,key in [('Chamadas presentes no corpo','calls'),('Expressões de retorno','returns'),('Exceções explícitas','raises')]:
                if s.get(key):body+='<h3>'+title+'</h3><pre>'+esc('\n'.join(s[key]))+'</pre>'
            if s.get('guards'):body+='<h3>Condições de controle e validação</h3>'+''.join('<p><a href="#L'+str(g['line'])+'">L'+str(g['line'])+'</a> <code>'+esc(g['text'])+'</code></p>' for g in s['guards'])
            body+='<p><a href="#L'+str(s['line'])+'">Ler implementação completa</a></p></details>'
        body+='<h2 id="codigo">Código integral</h2><pre><code>'+''.join('<span class="line" id="L'+str(i)+'"><a class="ln" href="#L'+str(i)+'">'+str(i)+'</a>'+esc(line)+'</span>' for i,line in enumerate(text.splitlines(),1))+'</code></pre>'
        write(OUT/'codigo'/(rid+'.html'),page(row['path'],body,'../index.html'))
    body='<p>Referência integral dos arquivos de implementação, testes e cópias de homologação incluídos no inventário. O código é uma fotografia de leitura. Para editar, abra o arquivo original indicado no cabeçalho. Use Ctrl+F para encontrar arquivos e símbolos.</p>'
    body+='<p>'+str(len(rows))+' arquivos · '+str(sum(r['lines'] for r in rows))+' linhas · '+str(sum(len(r.get('symbols',[])) for r in rows))+' símbolos.</p>'
    for name,items in sorted(buckets.items()):
        body+='<h2>'+esc(name)+'</h2><table><tr><th>Arquivo</th><th>Papel</th><th>Linhas</th><th>Símbolos</th></tr>'
        for row in items:body+='<tr><td><a href="codigo/'+row['id']+'.html">'+esc(row['path'])+'</a></td><td>'+row['role']+'</td><td>'+str(row['lines'])+'</td><td>'+str(len(row.get('symbols',[])))+'</td></tr>'
        body+='</table>'
    write(OUT/'referencia.html',page('Referência integral do código',body))
    symbol_body='<p>Índice dos símbolos nomeados encontrados por análise sintática. Use Ctrl+F. Cada ligação abre o código na linha da definição.</p>'
    for name,items in sorted(buckets.items()):
        symbol_body+='<h2>'+esc(name)+'</h2>'
        for row in items:
            if not row.get('symbols'):continue
            symbol_body+='<h3>'+esc(row['path'])+'</h3><p>'+ ' · '.join('<a href="codigo/'+row['id']+'.html#L'+str(s['line'])+'">'+esc(s['name'])+'</a>' for s in row['symbols'])+'</p>'
    write(OUT/'simbolos.html',page('Índice de funções classes e tipos',symbol_body))
    write(OUT/'despacho-http.json',json.dumps(api,ensure_ascii=False,indent=2))
    # Resolve source references in hand-authored chapters without guessing line numbers.
    bypath={r['path']:r for r in rows}
    for path in sorted(OUT.glob('*.md')):
        chapter=path.read_text(encoding='utf-8')
        def link(m):
            name=m[1];symbol=m[2];r=bypath.get(name)
            if r is None:raise ValueError('Fonte fora do inventário: '+name)
            anchor=''
            if symbol:
                match=next((s for s in r.get('symbols',[]) if s['name']==symbol),None)
                if match is None:raise ValueError('Símbolo não encontrado: '+name+'::'+symbol)
                anchor='#L'+str(match['line'])
            return '['+(symbol or name)+'](codigo/'+r['id']+'.html'+anchor+')'
        chapter=re.sub(r'\{\{fonte:([^}|]+)(?:\|([^}]+))?\}\}',link,chapter)
        title=next((l[2:] for l in chapter.splitlines() if l.startswith('# ')),path.stem)
        chapter_body=re.sub(r'^# [^\n]+\n','',chapter,count=1)
        write(path.with_suffix('.html'),page(title,markdown_html(chapter_body)))
    report={'source_files':len(rows),'lines':sum(r['lines'] for r in rows),'symbols':sum(len(r.get('symbols',[])) for r in rows),'groups':{k:len(v) for k,v in sorted(buckets.items())},'parse_errors':[{'path':r['path'],'error':r['parse_error']} for r in rows if 'parse_error' in r],'scope_excludes':sorted(SKIP),'method':'Python AST e TypeScript Compiler API; leitura de arquivos sem importar aplicações ou abrir bancos'}
    write(OUT/'cobertura.json',json.dumps(report,ensure_ascii=False,indent=2))
    published=['index.html','referencia.html','simbolos.html','inventario.json','cobertura.json','despacho-http.json','publicados.json','verificacao.json']
    published += [p.with_suffix('.html').name for p in OUT.glob('*.md') if p.stem!='index']
    published += ['codigo/'+r['id']+'.html' for r in rows]
    write(OUT/'publicados.json',json.dumps(sorted(set(published)),ensure_ascii=False,indent=2))
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
