"""Audita referências documentais sem iniciar ferramentas ou alterar bases."""
from __future__ import annotations
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import sys
from urllib.parse import unquote, urlsplit

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'dados/documentacao/sistema'

class Links(HTMLParser):
    def __init__(self):
        super().__init__();self.links=[];self.ids=set();self.scripts=[]
        self.source_lines=[];self.line_parts=None;self.line_number=False
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if 'id' in attrs:self.ids.add(attrs['id'])
        if tag=='a' and 'href' in attrs:self.links.append(attrs['href'])
        if tag=='script':self.scripts.append(attrs)
        if tag=='span' and attrs.get('class')=='line':self.line_parts=[]
        if self.line_parts is not None and tag=='a' and attrs.get('class')=='ln':self.line_number=True
    def handle_endtag(self,tag):
        if tag=='a':self.line_number=False
        if tag=='span' and self.line_parts is not None:
            self.source_lines.append(''.join(self.line_parts));self.line_parts=None
    def handle_data(self,data):
        if self.line_parts is not None and not self.line_number:self.line_parts.append(data)

def main():
    rows=json.loads((OUT/'inventario.json').read_text(encoding='utf-8'))
    published=json.loads((OUT/'publicados.json').read_text(encoding='utf-8'))
    errors=[];cache={};checked=0;anchors=0;destinations={}
    published_set=set(published)
    resolved_out=OUT.resolve()
    def parse(path):
        if path not in cache:
            p=Links();p.feed(path.read_text(encoding='utf-8'));cache[path]=p
        return cache[path]
    for row in rows:
        source=ROOT/row['path']
        raw=source.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=row['sha256']:errors.append('Fonte alterada após geração: '+row['path'])
        if row.get('parse_error'):errors.append('Erro sintático: '+row['path']+' '+row['parse_error'])
        target=OUT/'codigo'/(row['id']+'.html')
        if not target.is_file():errors.append('Código ausente: '+row['path'])
        else:
            p=parse(target)
            if p.source_lines!=raw.decode('utf-8-sig',errors='replace').splitlines():errors.append('Código exibido difere da fonte: '+row['path'])
            expected={'L'+str(i) for i in range(1,row['lines']+1)}
            if not expected<=p.ids:errors.append('Linhas ausentes: '+row['path'])
            for symbol in row.get('symbols',[]):
                if not (1<=symbol['line']<=symbol['end']<=row['lines']):errors.append('Intervalo de símbolo inválido: '+row['path'])
    for relative in published:
        path=(OUT/relative).resolve()
        if not path.is_relative_to(OUT.resolve()):errors.append('Publicação fora da raiz: '+relative);continue
        if relative=='verificacao.json':continue
        if not path.is_file():errors.append('Arquivo publicado ausente: '+relative);continue
        if path.suffix!='.html':continue
        parsed=parse(path)
        if parsed.scripts:errors.append('Script inesperado no HTML estático: '+relative)
        for link in parsed.links:
            u=urlsplit(link)
            if u.scheme or u.netloc:continue
            if not u.path:
                dest=path
            else:
                lookup=(path.parent,u.path)
                if lookup not in destinations:
                    dest=(path.parent/unquote(u.path)).resolve()
                    destinations[lookup]=dest if dest.is_relative_to(resolved_out) and dest.is_file() else None
                dest=destinations[lookup]
                if dest is None:errors.append('Link inválido: '+relative+' -> '+link);continue
            checked+=1
            if dest.relative_to(resolved_out).as_posix() not in published_set:errors.append('Destino fora do catálogo: '+relative+' -> '+link)
            if u.fragment:
                anchors+=1
                if u.fragment not in parse(dest).ids:errors.append('Âncora ausente: '+relative+' -> '+link)
    chapters=list(OUT.glob('*.md'))
    for p in chapters:
        text=p.read_text(encoding='utf-8')
        if not text.startswith('# '):errors.append('Capítulo sem título: '+p.name)
        if '{{fonte:' in p.with_suffix('.html').read_text(encoding='utf-8'):errors.append('Marcador não resolvido: '+p.name)
    result={'status':'ok' if not errors else 'falhou','source_files':len(rows),'chapters':len(chapters),'html_pages':len(cache),'links_checked':checked,'anchors_checked':anchors,'errors':errors,'meaning':'Auditoria estática de documentação; não executa suítes funcionais das ferramentas nem validação de campo.'}
    (OUT/'verificacao.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0 if not errors else 1

if __name__=='__main__':sys.exit(main())
