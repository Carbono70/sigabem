// @vitest-environment node
import { IDBFactory, IDBObjectStore } from 'fake-indexeddb';
import { beforeEach, afterEach, expect, it, vi } from 'vitest';
import { strToU8 } from 'fflate';
import { createIdbStore, readInstalledMedia } from '../lib/package/idb-store';
import { installedMetadata } from '../lib/package/library';
import { mediaPackage } from './map-media-fixture';
import { installedKey } from '../lib/package/library';
import { parsePackageFile, verifyStoredPackage, type StoredPackage } from '../lib/package/importer';
import { bundleManifest } from './bundle-fixture';
import { createLocalMutationGuard } from '../lib/prototype';
beforeEach(()=>vi.stubGlobal('indexedDB',new IDBFactory()));afterEach(()=>{vi.unstubAllGlobals();vi.restoreAllMocks();});
async function pkg(id:string,version='1'){return parsePackageFile(`${id}.json`,strToU8(JSON.stringify({...bundleManifest(),package_id:id,package_version:version})));}
async function seed(active:StoredPackage,previous:StoredPackage){const db=await new Promise<IDBDatabase>((resolve,reject)=>{const q=indexedDB.open('campus-acessivel',1);q.onupgradeneeded=()=>q.result.createObjectStore('slots');q.onsuccess=()=>resolve(q.result);q.onerror=()=>reject(q.error);});await new Promise<void>((resolve,reject)=>{const t=db.transaction('slots','readwrite');t.objectStore('slots').put(active,'active');t.objectStore('slots').put(previous,'previous');t.objectStore('slots').put({unrelated:'kept'},'extra');t.oncomplete=()=>resolve();t.onerror=()=>reject(t.error);});db.close();}
it('idempotently migrates0.10 slots verbatim and lists lightweight metadata without blobs',async()=>{
 const a=await pkg('a'),p=await pkg('p');await seed(a,p);const store=createIdbStore();const rows=await store.listInstalled?.();expect(rows).toHaveLength(2);expect(rows?.map(r=>r.key).sort()).toEqual([installedKey(a),installedKey(p)].sort());expect(JSON.stringify(rows)).not.toContain('audio');expect(await store.getActive()).toEqual(a);expect(await store.getPrevious()).toEqual(p);
 expect(await createIdbStore().listInstalled?.()).toEqual(rows);expect(await store.getInstalled?.(installedKey(p))).toEqual(p);
});
it('preserves every installed map across switches, reload/offline reads and previous restore',async()=>{
 const store=createIdbStore(),a=await pkg('a'),b=await pkg('b'),c=await pkg('c');await store.commit(a);await store.commit(b);await store.commit(c);expect(await store.listInstalled?.()).toHaveLength(3);const saved=await store.getInstalled?.(installedKey(a));if(!saved)throw new Error('fixture');await store.commit(saved);expect(await store.getActive()).toEqual(a);expect(await store.getPrevious()).toEqual(c);await store.restorePrevious();expect(await store.getActive()).toEqual(c);expect(await createIdbStore().listInstalled?.()).toHaveLength(3);
});
it('same id/version/different original hash fails explicitly without writing slots/library',async()=>{
 const store=createIdbStore(),a=await pkg('a'),other=await parsePackageFile('changed.json',strToU8(JSON.stringify({...a.manifest,map_name:'Changed'})));await store.commit(a);await expect(store.commit(other)).rejects.toThrow('Conflito');expect(await store.getActive()).toEqual(a);expect(await store.getPrevious()).toBeNull();expect(await store.listInstalled?.()).toHaveLength(1);
});
it('quota abort after queued writes preserves both slots and all installed records',async()=>{
 const store=createIdbStore(),a=await pkg('a'),b=await pkg('b'),c=await pkg('c');await store.commit(a);await store.commit(b);const original=IDBObjectStore.prototype.put;vi.spyOn(IDBObjectStore.prototype,'put').mockImplementation(function(this:IDBObjectStore,value:unknown,key?:IDBValidKey){const q=original.call(this,value,key);if(this.name==='slots'&&key==='active')this.transaction.abort();return q;});
 await expect(store.commit(c)).rejects.toThrow();expect(await store.getActive()).toEqual(b);expect(await store.getPrevious()).toEqual(a);expect(await store.listInstalled?.()).toHaveLength(2);
});
it('installed switch fully verifies before journey consent; cancel preserves map and progress',async()=>{
 const store=createIdbStore(),a=await pkg('a'),b=await pkg('b');await store.commit(a);await store.commit(b);let progress='running';const consent=vi.fn().mockResolvedValue(false);const result=await createLocalMutationGuard().run(async()=>{const p=await store.getInstalled?.(installedKey(a));if(!p)throw new Error('missing');await verifyStoredPackage(p);return p;},()=>true,consent,()=>{progress='ended';},p=>store.commit(p));expect(result).toBeNull();expect(progress).toBe('running');expect(await store.getActive()).toEqual(b);expect(consent).toHaveBeenCalledOnce();
});
it('v1 media migration preserves original bytes offline without payload reads on media/list access',async()=>{
 const a=await mediaPackage(),b=await pkg('legacy');await seed(a,b);const store=createIdbStore();await store.listInstalled?.();
 const get=vi.spyOn(IDBObjectStore.prototype,'get'),all=vi.spyOn(IDBObjectStore.prototype,'getAll');
 expect((await readInstalledMedia(installedKey(a))).media).toEqual(a.media);expect(await readInstalledMedia(installedKey(b))).toEqual({});await store.listInstalled?.();
 expect(get.mock.instances.map(s=>(s as IDBObjectStore).name)).not.toContain('installed');expect(all.mock.instances.map(s=>(s as IDBObjectStore).name)).toEqual(['installed-metadata']);
 expect(await store.getActive()).toEqual(a);
});
it('v2 migration streams all library records including non-slot maps and leaves slots unchanged',async()=>{
 const a=await mediaPackage('a'),b=await mediaPackage('b'),c=await mediaPackage('c');
 const db=await new Promise<IDBDatabase>((resolve,reject)=>{const r=indexedDB.open('campus-acessivel',2);r.onupgradeneeded=()=>{for(const name of ['slots','installed','installed-metadata'])r.result.createObjectStore(name);};r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error);});
 await new Promise<void>((resolve,reject)=>{const t=db.transaction(['slots','installed','installed-metadata'],'readwrite');t.objectStore('slots').put(a,'active');t.objectStore('slots').put(b,'previous');for(const p of [a,b,c]){const key=installedKey(p);t.objectStore('installed').put(p,key);t.objectStore('installed-metadata').put(installedMetadata(p,key),key);}t.oncomplete=()=>resolve();t.onerror=()=>reject(t.error);});db.close();
 const store=createIdbStore();expect(await store.listInstalled?.()).toHaveLength(3);expect((await readInstalledMedia(installedKey(c))).media).toEqual(c.media);expect(await store.getActive()).toEqual(a);expect(await store.getPrevious()).toEqual(b);expect(await createIdbStore().listInstalled?.()).toHaveLength(3);
});
it('media write quota failure rolls back every library store and slot',async()=>{
 const a=await mediaPackage('a'),b=await mediaPackage('b'),c=await mediaPackage('c'),store=createIdbStore();await store.commit(a);await store.commit(b);
 const put=IDBObjectStore.prototype.put;vi.spyOn(IDBObjectStore.prototype,'put').mockImplementation(function(this:IDBObjectStore,value:unknown,key?:IDBValidKey){const request=put.call(this,value,key);if(this.name==='installed-media')this.transaction.abort();return request;});
 await expect(store.commit(c)).rejects.toThrow();expect(await store.getActive()).toEqual(b);expect(await store.getPrevious()).toEqual(a);expect(await store.listInstalled?.()).toHaveLength(2);expect((await readInstalledMedia(installedKey(a))).media).toEqual(a.media);expect(await readInstalledMedia(installedKey(c))).toEqual({});
});
it('deletes payload, metadata, media and BOTH matching slots without resurrection',async()=>{
 const a=await mediaPackage('a'),store=createIdbStore();await store.commit(a);await store.commit(a);
 await store.deleteInstalled?.(installedKey(a));
 const reopened=createIdbStore();expect(await reopened.getActive()).toBeNull();expect(await reopened.getPrevious()).toBeNull();
 expect(await reopened.getInstalled?.(installedKey(a))).toBeNull();expect(await reopened.listInstalled?.()).toEqual([]);expect(await readInstalledMedia(installedKey(a))).toEqual({});
 await reopened.restorePrevious();expect(await reopened.getActive()).toBeNull();
});
it('deleting an inactive map leaves unrelated slots and media intact',async()=>{
 const a=await mediaPackage('a'),b=await mediaPackage('b'),c=await mediaPackage('c'),store=createIdbStore();
 await store.commit(a);await store.commit(b);await store.commit(c);await store.deleteInstalled?.(installedKey(a));
 expect(await store.getActive()).toEqual(c);expect(await store.getPrevious()).toEqual(b);expect(await store.listInstalled?.()).toHaveLength(2);expect((await readInstalledMedia(installedKey(b))).media).toEqual(b.media);
});
it('deletion abort rolls back all payloads, media, metadata and slots',async()=>{
 const a=await mediaPackage('a'),store=createIdbStore();await store.commit(a);await store.commit(a);
 const del=IDBObjectStore.prototype.delete;vi.spyOn(IDBObjectStore.prototype,'delete').mockImplementation(function(this:IDBObjectStore,key:IDBValidKey|IDBKeyRange){const q=del.call(this,key);if(this.name==='installed-media')this.transaction.abort();return q;});
 await expect(store.deleteInstalled?.(installedKey(a))).rejects.toThrow();expect(await store.getActive()).toEqual(a);expect(await store.getPrevious()).toEqual(a);expect(await store.getInstalled?.(installedKey(a))).toEqual(a);expect(await store.listInstalled?.()).toHaveLength(1);expect((await readInstalledMedia(installedKey(a))).media).toEqual(a.media);
});
it('removes migrated hashless previous slot exactly, never restoring it on reopening',async()=>{
 const a=await pkg('a'),b=await pkg('b');delete a.sourceSha256;delete b.sourceSha256;await seed(a,b);
 const store=createIdbStore();await store.listInstalled?.();await store.deleteInstalled?.(installedKey(b,'previous'));
 expect(await store.getPrevious()).toBeNull();expect(await store.getActive()).toEqual(a);await createIdbStore().restorePrevious();expect(await store.getActive()).toEqual(a);expect(await store.listInstalled?.()).toHaveLength(1);
});
it('same id/version but different exact hash in a slot is not deleted',async()=>{
 const a=await pkg('a'),different={...a,sourceSha256:'f'.repeat(64)};await seed(different,a);
 const store=createIdbStore();await store.listInstalled?.();await store.deleteInstalled?.(installedKey(a));
 expect(await store.getActive()).toEqual(different);expect(await store.getPrevious()).toBeNull();expect(await store.getInstalled?.(installedKey(different))).toEqual(different);
});
it('deletes duplicate legacy keys of the exact map after migration and restoration',async()=>{
 const a=await pkg('legacy');delete a.sourceSha256;await seed(a,a);const store=createIdbStore();await store.listInstalled?.();await store.restorePrevious();
 await store.deleteInstalled?.(installedKey(a));expect(await createIdbStore().listInstalled?.()).toEqual([]);expect(await store.getActive()).toBeNull();expect(await store.getPrevious()).toBeNull();await store.restorePrevious();expect(await store.getActive()).toBeNull();
});

