import { isScreenReaderText } from "./package/compatibility";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { parsePackageFile, preflightPackageFileSize, verifyStoredPackage, type PackageStore, type StoredPackage } from "./package/importer";
import { startSession, type ReadingMode, type Session, type SessionPurpose } from "./navigation";
import type { JourneyLocalities } from './package/localities';
import { parsePrefs, type Prefs } from "./prefs";
import { createLocalMutationGuard, mapName, migrateSession } from "./prototype";
import { assertCatalogSuccessor, releaseAvailability, type MapCatalog, type MapRelease } from "./package/repository";
import { canReadDistribution, privateCatalog, privateDownload, RepositoryAccessError } from "./distribution-api";
import { reviewAccess as computeReviewAccess, type ReviewAccess, type ReviewContext } from "./review/model";
import { supabase } from "@/integrations/homologation/client";
import { HOMOLOGATION_MESSAGE } from "./homologation";
import { createPartialCache, partialKey } from "./package/partial-cache";
import { DISTRIBUTION_SOURCE } from "./distribution-access";
import { MAP_CATALOG_URL } from "./repository-config";
import { AlertDialog, AlertDialogContent, AlertDialogTitle, AlertDialogDescription, AlertDialogFooter, AlertDialogAction, AlertDialogCancel } from "@/components/ui/alert-dialog";
export type { FontScale, Prefs, OutputMode } from "./prefs";
import { catalogCompatibility } from "./package/catalog-compatibility";
import { installedKey, type InstalledMap } from "./package/library";
import { evaluateRouteChoices } from "./route-preferences";
const PREFS_KEY = "ca.prefs";
const SESSION_KEY = "ca.session";
interface Ctx {
 installedMaps: InstalledMap[]; activateInstalled: (key: string) => Promise<boolean>;
 deleteInstalled: (key: string) => Promise<boolean>;
 ready: boolean; storageReady: boolean; pkg: StoredPackage | null; previous: StoredPackage | null; prefs: Prefs;
 packageError: string; hasPrevious: boolean;
 setPrefs: (p: Prefs) => void; session: Session | null; setSession: (s: Session | null) => void;
 beginSession: (routeId: string, purpose?: SessionPurpose, mode?: ReadingMode, places?: JourneyLocalities, departurePrepared?: boolean) => void;
 navigationActive: boolean; importFile: (f: File) => Promise<StoredPackage | null>;
 restorePrevious: () => Promise<void>; endJourney: () => Promise<boolean>;
 confirm: (title: string, description: string, action?: string, cancel?: string) => Promise<boolean>;
  repositoryAuth: "signed-out" | "signed-in"; signOutRepository: () => Promise<void>;
  catalog: MapCatalog | null; catalogState: "unconfigured" | "checking" | "ready" | "error" | "offline" | "signed-out" | "denied" | "expired";
  catalogError: string; checkUpdates: (manual?: boolean) => Promise<void>;
  downloadMap: (release: MapRelease) => Promise<void>; cancelDownload: () => void;
  keepCurrentMap: () => void;
  partialDownloads:string[]; discardPartial:(release:MapRelease)=>Promise<void>;
  repositoryUserId: string | null; reviewAccess: ReviewAccess; reviewEnabled: boolean;
  enableReviewMode: () => Promise<void>; disableReviewMode: () => void;
  reviewCapture: ReviewContext | null; setReviewCapture: (c: ReviewContext | null) => void;
  download: { phase: "idle" | "downloading" | "validating" | "consent"; received: number; total: number; message: string; error: boolean };
}
const AppCtx = createContext<Ctx | null>(null);
export function AppStateProvider({ children }: { children: ReactNode }) {
 const [store, setStore] = useState<PackageStore | null>(null);
 const [ready, setReady] = useState(false);
 const [pkg, setPkg] = useState<StoredPackage | null>(null);
 const [installedMaps, setInstalledMaps] = useState<InstalledMap[]>([]);
 const [previous, setPrevious] = useState<StoredPackage | null>(null);
 const [packageError, setPackageError] = useState("");
 const [hasPrevious, setHasPrevious] = useState(false);
 const [prefs, setPrefsState] = useState<Prefs>(() => parsePrefs(null));
 const [session, setSessionState] = useState<Session | null>(null);
 const sessionRef = useRef<Session | null>(null);
 const [guard] = useState(createLocalMutationGuard);
 const pending = useRef<((choice: boolean) => void) | null>(null);
 const [dialog, setDialog] = useState<{ title: string; description: string; action: string; cancel: string } | null>(null);
  const [catalog, setCatalog] = useState<MapCatalog | null>(null);
  const [catalogState, setCatalogState] = useState<Ctx["catalogState"]>("signed-out");
  const [catalogError, setCatalogError] = useState(HOMOLOGATION_MESSAGE);
  const checkRef = useRef<Promise<void> | null>(null);
  const catalogRef = useRef<MapCatalog | null>(null);
  const lastCheck = useRef<number>(-Infinity);
  const [download, setDownload] = useState<Ctx["download"]>({ phase: "idle", received: 0, total: 0, message: "", error: false });
  const downloadController = useRef<AbortController | null>(null);
  const [partialCache]=useState(createPartialCache);
  const [partialDownloads,setPartialDownloads]=useState<string[]>([]);
  const [repositoryAuth, setRepositoryAuth] = useState<Ctx["repositoryAuth"]>("signed-out");
  const tokenRef = useRef<string | null>(null);
  const userRef = useRef<string | null>(null);
  const [repositoryUserId, setRepositoryUserId] = useState<string | null>(null);
  const [verifiedUserId, setVerifiedUserId] = useState<string | null>(null);
  const [online, setOnline] = useState(true);
  const [reviewEnabled, setReviewEnabled] = useState(false); // never persisted: default normal mode on every start
  const [reviewCapture, setReviewCapture] = useState<ReviewContext | null>(null);
  const epoch = useRef(0);
  const catalogController = useRef<AbortController | null>(null);
  const checkUpdates = useCallback((manual = false): Promise<void> => {
    const token = tokenRef.current;
    if (!token) return Promise.resolve();
    if (checkRef.current) return checkRef.current;
    if (Date.now() - lastCheck.current < (manual ? 2000 : 60000)) return Promise.resolve();
    if (!navigator.onLine) { setCatalogState("offline"); setCatalogError("Sem conexão. Seu mapa guardado continua disponível."); return Promise.resolve(); }
    lastCheck.current = Date.now();
    setCatalogState("checking"); setCatalogError("");
    const generation = epoch.current; const controller = new AbortController(); catalogController.current = controller; const checkedUser = userRef.current;
    const promise = privateCatalog(token, controller.signal).then(next => {
        if (generation !== epoch.current || controller.signal.aborted) return;
        assertCatalogSuccessor(catalogRef.current, next);
        catalogRef.current = next; setCatalog(next); setCatalogState("ready"); setVerifiedUserId(checkedUser);
        if(checkedUser)void Promise.all(next.maps.map(async r=>await partialCache.has(partialKey(DISTRIBUTION_SOURCE,checkedUser,r))?r.release_id??"":"")).then(ids=>{if(generation===epoch.current)setPartialDownloads(ids.filter(Boolean));}).catch(()=>undefined);
    }).catch(e => { if (generation !== epoch.current || controller.signal.aborted) return; if (token !== tokenRef.current) { checkRef.current = null; lastCheck.current = -Infinity; void checkUpdates(); return; } setCatalog(null); if (e instanceof RepositoryAccessError) { catalogRef.current = null; downloadController.current?.abort(); setVerifiedUserId(null); } setCatalogState(e instanceof RepositoryAccessError ? (e.status === 403 ? "denied" : "expired") : navigator.onLine ? "error" : "offline"); setCatalogError(e instanceof Error ? e.message : "Não foi possível conferir atualizações."); }).finally(() => { if (generation === epoch.current && catalogController.current === controller) checkRef.current = null; });
    checkRef.current = promise; return promise;
  }, []);
  useEffect(() => {
    const reset = (token: string | null, userId: string | null) => {
      const oldUser=userRef.current;if(oldUser&&oldUser!==userId)void partialCache.clearUser(oldUser).catch(()=>undefined);setPartialDownloads([]);
      epoch.current++; tokenRef.current = token; userRef.current = token ? userId : null; setRepositoryUserId(token ? userId : null); setVerifiedUserId(null); setReviewEnabled(false); setReviewCapture(null); catalogController.current?.abort(); downloadController.current?.abort();
      if (downloadController.current) { pending.current?.(false); pending.current = null; setDialog(null); }
      catalogRef.current = null; setCatalog(null); checkRef.current = null; lastCheck.current = -Infinity;
      setCatalogError(""); setRepositoryAuth(token ? "signed-in" : "signed-out"); setCatalogState(token ? "checking" : "signed-out");
      if (token) void checkUpdates();
    };
    try {
    const { data: subscription } = supabase.auth.onAuthStateChange((event, session) => {
      if (event === "TOKEN_REFRESHED") { if (!session?.access_token) reset(null, null); else tokenRef.current = session.access_token; return; }
      if (event !== "SIGNED_IN" && event !== "SIGNED_OUT" && event !== "INITIAL_SESSION") return;
      if ((session?.access_token ?? null) !== tokenRef.current) reset(session?.access_token ?? null, session?.user?.id ?? null);
    });
    return () => subscription.subscription.unsubscribe();
    } catch {
      // A portable/local-only installation must still import and use offline maps.
      // Failure to configure repository auth grants neither repository nor annotation access.
      reset(null,null);
      setCatalogError('Repositório indisponível nesta instalação. Os mapas locais continuam disponíveis.');
      return;
    }
  }, [checkUpdates]);
  useEffect(() => {
    setOnline(navigator.onLine);
    const online = () => { setOnline(true); void checkUpdates(); };
    const offline = () => { setOnline(false); setCatalogState("offline"); setCatalogError("Sem conexão. Seu mapa guardado continua disponível."); };
    window.addEventListener("online", online); window.addEventListener("offline", offline);
    return () => { window.removeEventListener("online", online); window.removeEventListener("offline", offline); downloadController.current?.abort(); };
  }, [checkUpdates]);
 const confirm = (title: string, description: string, action = "Encerrar e continuar", cancel = "Continuar no trajeto") => new Promise<boolean>((resolve) => {
   if (pending.current) { resolve(false); return; }
   pending.current = resolve; setDialog({ title, description, action, cancel });
 });
 const answer = (choice: boolean) => { const resolve = pending.current; pending.current = null; setDialog(null); resolve?.(choice); };
 const reload = useCallback(async (s: PackageStore) => {
   const errors: string[] = [];
   const read = async (slot: "active" | "previous") => {
     try {
       const p = await (slot === "active" ? s.getActive() : s.getPrevious());
       if (slot === "previous") setHasPrevious(p !== null);
       if (p) await verifyStoredPackage(p);
       return p;
     } catch (e) { errors.push(e instanceof Error ? e.message : "Não foi possível reabrir o mapa guardado."); return null; }
   };
   const activePackage = await read("active");
   const previousPackage = await read("previous");
   setInstalledMaps(await s.listInstalled?.() ?? []);
   setPkg(activePackage); setPrevious(previousPackage); setPackageError(errors.join(" "));
 }, []);
 useEffect(() => {
   const raw = localStorage.getItem(PREFS_KEY);
   const p = parsePrefs(raw);
   if (!raw) p.highContrast = window.matchMedia?.("(prefers-contrast: more)").matches === true;
   setPrefsState(p);
   const s = migrateSession(localStorage.getItem(SESSION_KEY)); sessionRef.current = s; setSessionState(s);
   import("./package/idb-store").then(async ({ createIdbStore }) => { const s = createIdbStore(); setStore(s); await reload(s); }).catch(() => setPackageError("Armazenamento local indisponível. Tente reabrir o aplicativo.")).finally(() => setReady(true));
 }, [reload]);
 useEffect(() => { document.documentElement.style.fontSize = `${125 * prefs.fontScale / 100}%`; document.documentElement.classList.toggle("hc", prefs.highContrast); }, [prefs]);
 const setPrefs = (p: Prefs) => {
   const next = isScreenReaderText(pkg?.manifest) && p.outputMode === "screen_reader" && prefs.outputMode === "app_audio"
     ? { ...p, outputMode: prefs.outputMode, audioChoiceMade: prefs.audioChoiceMade }
     : p;
   setPrefsState(next); localStorage.setItem(PREFS_KEY, JSON.stringify(next));
 };
 const setSession = (s: Session | null) => {
   const current = sessionRef.current;
   if (s && current && !current.arrived && (s.routeId !== current.routeId || s.packageId !== current.packageId || s.packageVersion !== current.packageVersion)) throw new Error("Encerre o trajeto em andamento antes de iniciar outro.");
   sessionRef.current = s; setSessionState(s);
   if (s) localStorage.setItem(SESSION_KEY, JSON.stringify(s)); else localStorage.removeItem(SESSION_KEY);
 };
 const active = () => !!sessionRef.current && !sessionRef.current.arrived;
 const endConsent = () => confirm("Deseja encerrar o trajeto?", "O progresso será encerrado. Seu mapa será mantido se a troca falhar.");
 const endWithRollback = () => { const before = sessionRef.current; setSession(null); return () => setSession(before); };
 const reviewAccess = computeReviewAccess({ userId: repositoryUserId, verifiedUserId, catalogState, online });
 useEffect(() => { if (reviewAccess !== "write") setReviewEnabled(false); if (reviewAccess === "none") setReviewCapture(null); }, [reviewAccess]);
 const value = useMemo<Ctx>(() => ({
    repositoryUserId, reviewAccess, reviewEnabled, reviewCapture, setReviewCapture,partialDownloads,
    discardPartial:async release=>{const user=userRef.current;if(!user||downloadController.current)return;try{await partialCache.clear(partialKey(DISTRIBUTION_SOURCE,user,release));setPartialDownloads(ids=>ids.filter(id=>id!==release.release_id));}catch(e){setDownload(d=>({...d,message:e instanceof Error?e.message:"Não foi possível descartar o download parcial.",error:true}));}},
    disableReviewMode: () => { setReviewEnabled(false); setReviewCapture(null); },
    enableReviewMode: async () => {
      const token = tokenRef.current; const user = userRef.current; const generation = epoch.current;
      if (!token || !user) throw new Error(HOMOLOGATION_MESSAGE);
      if (!navigator.onLine) throw new Error("Sem conexão. Para ativar o modo anotado, conecte-se à internet.");
      try { await canReadDistribution(token); }
      catch (e) {
        if (generation !== epoch.current) throw new Error("Acesso alterado. Tente novamente.");
        if (e instanceof RepositoryAccessError) { setVerifiedUserId(null); setCatalog(null); catalogRef.current = null; setCatalogState(e.status === 403 ? "denied" : "expired"); setCatalogError(e.message); }
        throw new Error(e instanceof Error ? e.message : "Não foi possível confirmar seu acesso.");
      }
      if (generation !== epoch.current || tokenRef.current !== token) throw new Error("Acesso alterado. Tente novamente.");
      setVerifiedUserId(user); setReviewEnabled(true); if (catalogRef.current === null) { lastCheck.current = -Infinity; void checkUpdates(true); }
    },
   installedMaps, deleteInstalled: async key => {
     if (!store?.deleteInstalled || !store.getInstalled) throw new Error("Armazenamento local indisponível.");
     let target: StoredPackage | null = null;
     const linked = () => !!target && sessionRef.current?.packageId === target.manifest.package_id && sessionRef.current.packageVersion === target.manifest.package_version;
     const result = await guard.run(async () => {
       target = await store.getInstalled?.(key) ?? null;
       if (!target) throw new Error("Mapa instalado não encontrado.");
       return target;
     }, () => true, () => confirm("Apagar mapa?",
       `${target ? mapName(target.manifest) : "Mapa"} — versão ${target?.manifest.package_version}. O mapa será apagado somente deste aparelho e precisará ser importado novamente. O arquivo ZIP original, catálogo, preferências, outros mapas e anotações serão mantidos.${linked() ? " O trajeto vinculado a este mapa será encerrado após a exclusão." : ""}`,
       linked() ? "Encerrar trajeto e apagar mapa" : "Apagar mapa", "Cancelar"), () => {}, async () => {
       await store.deleteInstalled?.(key);
       if (linked()) setSession(null);
       await reload(store);
     });
     return result !== null;
   }, activateInstalled: async key => {
     if (!store?.getInstalled) throw new Error("Armazenamento local indisponível.");
     if (pkg && installedKey(pkg) === key) return true;
     const result = await guard.run(async () => { const p = await store.getInstalled?.(key); if (!p) throw new Error("Mapa instalado não encontrado."); await verifyStoredPackage(p); return p; }, active, endConsent, endWithRollback, async p => { await store.commit(p); await reload(store); });
     return !!result;
   },
   ready, storageReady: !!store, pkg, previous, packageError, hasPrevious, prefs: isScreenReaderText(pkg?.manifest) ? { ...prefs, outputMode: "screen_reader", audioChoiceMade: true } : prefs, setPrefs, session, setSession, navigationActive: active(), confirm,
    repositoryAuth, signOutRepository: async () => { const oldUser=userRef.current; if(oldUser)void partialCache.clearUser(oldUser).catch(()=>setDownload(d=>({...d,message:"Não foi possível apagar as partes locais; elas não podem ser retomadas sem entrar na mesma conta.",error:true})));setPartialDownloads([]); tokenRef.current = null; epoch.current++; catalogController.current?.abort(); if (downloadController.current) { downloadController.current.abort(); pending.current?.(false); pending.current = null; setDialog(null); } setDownload({ phase: "idle", received: 0, total: 0, message: "", error: false }); setCatalog(null); catalogRef.current = null; setRepositoryAuth("signed-out"); setCatalogState("signed-out"); setCatalogError(""); userRef.current = null; setRepositoryUserId(null); setVerifiedUserId(null); setReviewEnabled(false); setReviewCapture(null); await supabase.auth.signOut(); },
    catalog, catalogState, catalogError, checkUpdates, download,
    keepCurrentMap: () => {
      if (guard.isBusy() || downloadController.current) return;
      setDownload({ phase: "idle", received: 0, total: 0, message: "Mapa atual mantido. Nenhum download foi iniciado.", error: false });
    },
    cancelDownload: () => downloadController.current?.abort(),
    downloadMap: async release => {
      const token = tokenRef.current; const generation = epoch.current; const owner=userRef.current;
      if (!token || !owner || !store || !MAP_CATALOG_URL || guard.isBusy() || downloadController.current) return;
      if(catalogCompatibility(release).state === "incompatible") return;
      const currentRelease = catalogRef.current?.maps.find(r => r.package_id === release.package_id);
      if (catalogState !== "ready" || !currentRelease || JSON.stringify(currentRelease) !== JSON.stringify(release) || ["same", "conflict"].includes(releaseAvailability(pkg, release, MAP_CATALOG_URL))) return;
      const controller = new AbortController(); downloadController.current = controller;
      const assertOwner=()=>{controller.signal.throwIfAborted();if(generation!==epoch.current||userRef.current!==owner)throw new Error("Acesso encerrado. Mapa mantido.");};
      setDownload({ phase: "downloading", received: 0, total: release.bytes, message: "Baixando mapa…", error: false });
      try {
        const result = await guard.run(async () => {
          const p = await privateDownload(release, token, { userId:owner,cache:partialCache,assertOwner,signal: controller.signal,onPhase:(phase,part,total)=>{assertOwner();setDownload(d=>({...d,phase:phase==="parts"?"downloading":"validating",message:phase==="parts"?`Baixando parte ${part} de ${total}…`:phase==="reassemble"?"Remontando mapa…":"Verificando ZIP e áudios…"}));}, onProgress: (received, total) => {assertOwner();setDownload(d=>({...d,received,total,...(release.transport!=="multipart"?{phase:received===total?"validating" as const:"downloading" as const,message:received===total?"Verificando ZIP e áudios…":"Baixando mapa…"}:{}),error:false}));} });
          assertOwner();
          setDownload(d => ({ ...d, phase: "consent", message: "Arquivo validado. Aguardando ativação." })); return p;
        }, active, endConsent, endWithRollback, async p => { assertOwner(); await store.commit(p); await reload(store); if(release.transport==="multipart"){await partialCache.clear(partialKey(DISTRIBUTION_SOURCE,owner,release)).catch(()=>undefined);setPartialDownloads(ids=>ids.filter(id=>id!==release.release_id));} });
        if (generation === epoch.current) setDownload(d => ({ ...d, phase: "idle", message: result ? "Mapa baixado e guardado neste aparelho. Nenhum trajeto iniciado." : "Troca cancelada. Mapa e trajeto mantidos." }));
      } catch (e) { if (generation === epoch.current) { if (e instanceof RepositoryAccessError) { setCatalog(null); catalogRef.current = null; setCatalogState(e.status === 403 ? "denied" : "expired"); setCatalogError(e.message); } setDownload(d => ({ ...d, phase: "idle", error: !controller.signal.aborted, message: e instanceof Error ? e.message : "Download não concluído. Mapa e trajeto mantidos." })); } }
      finally { downloadController.current = null; if(generation===epoch.current&&owner&&release.transport==="multipart")void partialCache.has(partialKey(DISTRIBUTION_SOURCE,owner,release)).then(has=>{if(has&&generation===epoch.current)setPartialDownloads(ids=>[...new Set([...ids,release.release_id??""])]);}).catch(()=>undefined); }
    },
   beginSession: (routeId, purpose = "guidance", mode, places, departurePrepared = false) => {
     if (guard.isBusy() || pending.current) throw new Error("Aguarde a operação em andamento.");
     if (!pkg) throw new Error("Importe o mapa para consultar trajetos.");
     const current = sessionRef.current;
     const samePinnedSession = !!current && !current.arrived && current.packageId === pkg.manifest.package_id && current.packageVersion === pkg.manifest.package_version && current.routeId === routeId && (current.purpose ?? "guidance") === purpose
       && current.originLocality === places?.originLocality && current.destinationLocality === places?.destinationLocality && current.originParentLocality === places?.originParentLocality && current.destinationParentLocality === places?.destinationParentLocality;
     if (!samePinnedSession) {
       if (!prefs.routePreferencesCompleted) throw new Error("Salve as preferências do trajeto antes de iniciar.");
       const route = pkg.manifest.routes.find(item => item.id === routeId);
       if (route && !evaluateRouteChoices(pkg.manifest, [route], prefs.routePreferences).compatible.length) throw new Error("Este trajeto não atende às suas exigências. Revise as preferências antes de iniciar.");
     }
     setSession(startSession(pkg.manifest, routeId, current, purpose, mode ?? prefs.detailMode, places, departurePrepared));
   },
   endJourney: async () => {
     const result = await guard.run(async () => true, active, endConsent, () => setSession(null), async () => {});
     return result === true;
   },
   importFile: async (f) => {
     if (!store) throw new Error("Armazenamento local indisponível.");
     preflightPackageFileSize(f.size);
     return guard.run(async () => parsePackageFile(f.name, new Uint8Array(await f.arrayBuffer())), active, endConsent, endWithRollback, async p => { await store.commit(p); await reload(store); });
   },
   restorePrevious: async () => {
     if (!store) return;
     await guard.run(async () => { const p = await store.getPrevious(); if (!p) throw new Error("Nenhum mapa anterior guardado."); await verifyStoredPackage(p); return p; }, active, endConsent, endWithRollback, async () => { await store.restorePrevious(); await reload(store); });
   },
 // eslint-disable-next-line react-hooks/exhaustive-deps
  }), [installedMaps, ready, pkg, previous, packageError, hasPrevious, prefs, session, store, reload, guard, catalog, catalogState, catalogError, checkUpdates, download, repositoryAuth, repositoryUserId, reviewAccess, reviewEnabled, reviewCapture,partialDownloads]);
 return <AppCtx.Provider value={value}>{children}<AlertDialog open={!!dialog} onOpenChange={open => { if (!open) answer(false); }}><AlertDialogContent><AlertDialogTitle>{dialog?.title}</AlertDialogTitle><AlertDialogDescription>{dialog?.description}</AlertDialogDescription><AlertDialogFooter><AlertDialogCancel onClick={() => answer(false)}>{dialog?.cancel}</AlertDialogCancel><AlertDialogAction onClick={() => answer(true)}>{dialog?.action}</AlertDialogAction></AlertDialogFooter></AlertDialogContent></AlertDialog></AppCtx.Provider>;
}
export function useApp() { const c = useContext(AppCtx); if (!c) throw new Error("useApp fora do provider"); return c; }

