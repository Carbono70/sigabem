import { IDBFactory, IDBObjectStore } from 'fake-indexeddb';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { AppStateProvider, useApp } from '../lib/app-state';
import { createIdbStore } from '../lib/package/idb-store';
import { installedKey } from '../lib/package/library';
import { parsePackageFile, type StoredPackage } from '../lib/package/importer';
import { bundleManifest } from './bundle-fixture';
import { strToU8 } from 'fflate';
import { DEFAULT_PREFS } from '../lib/prefs';

let ctx: ReturnType<typeof useApp> | null = null;
function Probe(){ctx=useApp();return <p>{ctx.ready?'ready':'loading'}</p>;}
function app(){if(!ctx)throw new Error('Provider not mounted');return ctx;}
beforeEach(()=>{vi.stubGlobal('indexedDB',new IDBFactory());localStorage.clear();});
afterEach(()=>{cleanup();ctx=null;vi.restoreAllMocks();vi.unstubAllGlobals();});
async function map(id:string){return parsePackageFile(id+'.json',strToU8(JSON.stringify({...bundleManifest(),package_id:id,map_name:'Mapa fictício '+id})));}
async function setup(){
 const a=await map('a'),b=await map('b'),store=createIdbStore();await store.commit(a);await store.commit(b);
 localStorage.setItem('ca.prefs',JSON.stringify({...DEFAULT_PREFS,routePreferencesCompleted:true,fontScale:150}));
 localStorage.setItem('ca.session',JSON.stringify({id:'local-session',packageId:b.manifest.package_id,packageVersion:b.manifest.package_version,routeId:'grouped',consultIndex:1,confirmedIndex:0,arrived:false,paused:false,mode:'detalhado'}));
 localStorage.setItem('annotation-marker','preserved');
 render(<AppStateProvider><Probe/></AppStateProvider>);await screen.findByText('ready');return {a,b,store};
}
async function request(p:StoredPackage){let pending:Promise<boolean>=Promise.resolve(false);act(()=>{pending=app().deleteInstalled(installedKey(p));});await screen.findByRole('alertdialog');return {pending};}
it('cancel preserves maps, session and preferences and releases the mutation lock',async()=>{
 const {b,store}=await setup(),before=localStorage.getItem('ca.session'),prefs=localStorage.getItem('ca.prefs');const {pending}=await request(b);
 fireEvent.click(screen.getByRole('button',{name:'Cancelar'}));await act(async()=>{expect(await pending).toBe(false);});
 expect(await store.getActive()).toEqual(b);expect(localStorage.getItem('ca.session')).toBe(before);expect(localStorage.getItem('ca.prefs')).toBe(prefs);expect(app().installedMaps).toHaveLength(2);
});
it('linked session is kept throughout consent; successful commit clears it and reopening cannot resurrect the map',async()=>{
 const {b,store}=await setup(),prefs=localStorage.getItem('ca.prefs');const {pending}=await request(b);
 expect(localStorage.getItem('ca.session')).not.toBeNull();expect(await store.getActive()).toEqual(b);
 fireEvent.click(screen.getByRole('button',{name:'Encerrar trajeto e apagar mapa'}));await act(async()=>{expect(await pending).toBe(true);});
 expect(app().session).toBeNull();expect(localStorage.getItem('ca.session')).toBeNull();expect(app().pkg).toBeNull();expect(app().installedMaps).toHaveLength(1);expect(localStorage.getItem('ca.prefs')).toBe(prefs);expect(localStorage.getItem('annotation-marker')).toBe('preserved');
 cleanup();render(<AppStateProvider><Probe/></AppStateProvider>);await screen.findByText('ready');expect(app().session).toBeNull();expect(app().pkg).toBeNull();expect(await createIdbStore().getInstalled?.(installedKey(b))).toBeNull();
});
it('inactive/previous deletion never ends another map session',async()=>{
 const {a,b,store}=await setup(),before=localStorage.getItem('ca.session');const {pending}=await request(a);
 fireEvent.click(screen.getByRole('button',{name:'Apagar mapa'}));await act(async()=>{expect(await pending).toBe(true);});
 expect(await store.getActive()).toEqual(b);expect(await store.getPrevious()).toBeNull();expect(localStorage.getItem('ca.session')).toBe(before);expect(app().session?.packageId).toBe(b.manifest.package_id);
});
it('failed transaction preserves linked map and session and permits retry',async()=>{
 const {b,store}=await setup(),before=localStorage.getItem('ca.session');const original=IDBObjectStore.prototype.delete;
 const spy=vi.spyOn(IDBObjectStore.prototype,'delete').mockImplementation(function(this:IDBObjectStore,key:IDBValidKey|IDBKeyRange){const q=original.call(this,key);if(this.name==='installed-media')this.transaction.abort();return q;});
 const {pending}=await request(b);const failure=expect(pending).rejects.toThrow();fireEvent.click(screen.getByRole('button',{name:'Encerrar trajeto e apagar mapa'}));await act(async()=>{await failure;});
 expect(await store.getActive()).toEqual(b);expect(localStorage.getItem('ca.session')).toBe(before);expect(app().pkg).toEqual(b);spy.mockRestore();
 const retry=await request(b);fireEvent.click(screen.getByRole('button',{name:'Cancelar'}));await act(async()=>{await retry.pending;});
});
it('lock prevents start, import, restore, activation and second deletion while confirmation is open',async()=>{
 const {a,b}=await setup();const {pending}=await request(b);
 expect(()=>app().beginSession('grouped')).toThrow('Aguarde');await expect(app().activateInstalled(installedKey(a))).rejects.toThrow('Aguarde');
 await expect(app().restorePrevious()).rejects.toThrow('Aguarde');await expect(app().importFile(new File(['{}'],'other.json'))).rejects.toThrow('Aguarde');await expect(app().deleteInstalled(installedKey(a))).rejects.toThrow('Aguarde');
 fireEvent.click(screen.getByRole('button',{name:'Cancelar'}));await act(async()=>{await pending;});await waitFor(()=>expect(app().installedMaps).toHaveLength(2));
});
