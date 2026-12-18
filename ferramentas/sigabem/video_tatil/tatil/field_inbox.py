"""Read the configured field folder without changing or moving its originals."""
import hashlib
import shutil
import zipfile
from pathlib import Path
from mission_exchange import MAX_PACKAGE, decode, uid, require
from .video import atomic_json
from .missions import VIDEO_SUFFIXES


class FieldInbox:
    def __init__(self, directory, store, staging, uploads):
        self.directory=Path(directory).resolve();self.store=store
        self.staging=Path(staging);self.uploads=Path(uploads)

    def path(self, name):
        require(isinstance(name,str) and name not in ('','.', '..') and not any(c in name for c in ('/','\\',':','\x00')), 'Nome de arquivo local inválido.')
        path=(self.directory/name).resolve()
        require(path.parent==self.directory and path.is_file(), 'Arquivo não encontrado na pasta de campo.')
        require(path.suffix.lower() in (*VIDEO_SUFFIXES,'.zip'), 'Selecione um ZIP de resultados ou um vídeo.')
        return path

    @staticmethod
    def revision(path):
        stat=path.stat();return f'{stat.st_size}:{stat.st_mtime_ns}'

    def scan(self):
        if not self.directory.is_dir():return dict(directory=str(self.directory),exists=False,files=[])
        with self.store.db() as db:
            missions={m['id']:m for m in self.store.items(db,'mission')}
            received={e['id'] for e in self.store.items(db,'execution')}|{e['id'] for e in self.store.items(db,'capture')}
        rows=[];seen=set()
        for entry in sorted(self.directory.iterdir(),key=lambda p:p.name.casefold()):
            if not entry.is_file() or entry.suffix.lower() not in (*VIDEO_SUFFIXES,'.zip'):continue
            try:path=self.path(entry.name)
            except ValueError:continue
            row=dict(name=entry.name,bytes=path.stat().st_size,revision=self.revision(path),kind='results' if path.suffix.lower()=='.zip' else 'video')
            if row['kind']=='results':
                try:
                    require(row['bytes']<=MAX_PACKAGE,'ZIP excede o limite de 200 MB.')
                    with zipfile.ZipFile(path) as archive:
                        for member in ('manifest.json','results.json'):
                            require(archive.getinfo(member).file_size<=2*1024**2,'Índice do ZIP muito grande para a prévia da pasta.')
                        manifest=decode(archive.read('manifest.json'));results=decode(archive.read('results.json'))
                    require(isinstance(manifest,dict) and isinstance(results,dict),'Índice de resultados inválido.')
                    require(manifest.get('kind')=='results' and manifest.get('module_id')=='tactile','Este ZIP não é um retorno de vistoria tátil.')
                    executions=results.get('executions');require(isinstance(executions,list) and 0<len(executions)<=500,'Resultados inválidos.')
                    ids=[];numbers=[]
                    for e in executions:
                        require(isinstance(e,dict) and isinstance(e.get('id'),str),'Execução inválida.')
                        ids.append(e['id']);m=missions.get(e.get('mission_id'))
                        wanted=[r.get('segment_id') for r in e.get('segment_results',[]) if r.get('video_intervals')] if manifest.get('module_version')==3 else [e.get('segment_id')]
                        for sid in wanted:
                            s=next((s for s in m['segments'] if s['id']==sid),None) if m else None
                            numbers.append(s['number'] if s else 'missão não cadastrada')
                    row.update(execution_ids=ids,segments=numbers,received=all(k in received for k in ids),possible_copy=all(k in seen for k in ids))
                    seen.update(ids)
                except (ValueError,KeyError,TypeError,OSError,RuntimeError,zipfile.BadZipFile) as exc:
                    row['error']='Não foi possível ler este retorno: '+str(exc)
            rows.append(row)
            if len(rows)>=1000:break
        return dict(directory=str(self.directory),exists=True,files=rows)

    def stage(self, name, revision):
        path=self.path(name)
        require(self.revision(path)==revision,'O arquivo mudou. Atualize a pasta antes de importar.')
        require(path.suffix.lower()=='.zip','Selecione um ZIP de resultados.')
        require(0<path.stat().st_size<=MAX_PACKAGE,'Envie um ZIP de até 200 MB.')
        key=uid();dest=self.staging/(key+'.zip')
        try:
            shutil.copyfile(path,dest)
            require(self.revision(path)==revision,'O arquivo mudou durante a leitura. Atualize a pasta.')
            preview=self.store.receive(dest,preview=True)
            return {**preview,'upload_id':key}
        except Exception:
            dest.unlink(missing_ok=True);raise

    def video(self, name, revision):
        path=self.path(name)
        require(self.revision(path)==revision,'O arquivo mudou. Atualize a pasta antes de importar.')
        require(path.suffix.lower() in VIDEO_SUFFIXES and 0<path.stat().st_size<=4*1024**3,'Selecione um vídeo de até 4 GB.')
        temp=self.uploads/(uid()+'.part');digest=hashlib.sha256()
        try:
            with path.open('rb') as source,temp.open('wb') as target:
                for block in iter(lambda:source.read(1024*1024),b''):
                    target.write(block);digest.update(block)
            require(self.revision(path)==revision,'O arquivo mudou durante a leitura. Atualize a pasta.')
            upload=digest.hexdigest()+path.suffix.lower();dest=self.uploads/upload
            if dest.exists():temp.unlink()
            else:temp.replace(dest)
            atomic_json(self.uploads/(upload+'.json'),dict(name=path.name,bytes=path.stat().st_size))
            return dict(upload=upload,name=path.name)
        finally:temp.unlink(missing_ok=True)
