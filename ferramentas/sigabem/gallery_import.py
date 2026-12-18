"""Verified ZIP import. Source ZIP is deleted only after every entry is preserved."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import uuid
import zipfile
from media_repository import PHOTO, VIDEO

def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def import_zip(archive,root):
    root=Path(root).resolve();archive=Path(archive).resolve()
    if not archive.is_relative_to(root/'fotos/entrada') or archive.suffix.lower()!='.zip':raise ValueError('ZIP fora da entrada de fotos.')
    before=archive.stat(); checksum=digest(archive)
    run=checksum[:12]; staging=root/'.importacao'/run; staging.mkdir(parents=True,exist_ok=True)
    records=[]
    with zipfile.ZipFile(archive) as z:
        entries=[]
        for item in z.infolist():
            path=PurePosixPath(item.filename.replace('\\','/'))
            if path.is_absolute() or '..' in path.parts or any(':' in p for p in path.parts) or stat.S_ISLNK(item.external_attr>>16):raise ValueError('Caminho inseguro no ZIP: '+item.filename)
            if item.is_dir():continue
            entries.append((item,path))
        if not entries:raise ValueError('ZIP vazio; mantido para conferência.')
        for index,(item,path) in enumerate(entries):
            extension=path.suffix.lower()
            kind='photo' if extension in PHOTO else 'video' if extension in VIDEO else 'other'
            photo_folder='fotos/capas' if any(part.casefold()=='capas' for part in path.parts[:-1]) else 'fotos/entrada'
            base=root/(photo_folder if kind=='photo' else 'videos/entrada' if kind=='video' else 'outros')/('zip-'+run)
            target=(base/str(path)).resolve()
            if not target.is_relative_to(base.resolve()):raise ValueError('Destino inválido.')
            temp=staging/(str(index)+'.part')
            h=hashlib.sha256();length=0
            with z.open(item) as source,temp.open('wb') as out:
                for chunk in iter(lambda:source.read(1024*1024),b''):out.write(chunk);h.update(chunk);length+=len(chunk)
            if length!=item.file_size:raise ValueError('Tamanho divergente: '+item.filename)
            target.parent.mkdir(parents=True,exist_ok=True)
            actual=h.hexdigest()
            if target.exists() and digest(target)!=actual:target=target.with_name(target.stem+'-'+actual[:12]+target.suffix)
            if not target.exists():temp.replace(target)
            elif digest(target)==actual:temp.unlink()
            else:raise ValueError('Conflito de arquivo: '+str(target))
            if digest(target)!=actual:raise ValueError('Falha de integridade: '+str(target))
            records.append({'entry':item.filename,'path':str(target),'sha256':actual,'size':length,'kind':kind})
    after=archive.stat()
    if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns) or digest(archive)!=checksum:raise ValueError('ZIP mudou durante a importação; mantido.')
    report={'archive':archive.name,'sha256':checksum,'files':records,'deleted':False}
    reports=root/'importacoes';reports.mkdir(exist_ok=True);manifest=reports/(run+'.json')
    manifest.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    archive.unlink();report['deleted']=True
    manifest.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return report
