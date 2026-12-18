/**
 * Único ponto de registro do service worker. Nunca registra em dev, iframe,
 * pré-visualização ou ferramenta de edição. `?sw=off` desativa.
 */
export const PAGES_CACHE = "gc-pages";
export const APP_PAGES = ["/", "/mapa", "/coleta", "/arquivos", "/vistoria", "/repositorio", "/caminhada"];

function isRefusedContext(): boolean {
  if (!import.meta.env.PROD) return true;
  try {
    if (window.self !== window.top) return true;
  } catch {
    return true;
  }
  const h = window.location.hostname.toLowerCase();
  const first = h.split(".")[0] ?? "";
  const lovableish = /\.(lovable\.app|gpt-eng\.com|gptengineer\.run)$/.test(h);
  if (lovableish && /^(?:id-preview|preview)(?:-[a-z0-9]+)?--.+$/.test(first)) return true;
  if (lovableish && /^project--.+-dev$/.test(first)) return true;
  if (h === "lovableproject.com" || h.endsWith(".lovableproject.com")) return true;
  if (h === "lovableproject-dev.com" || h.endsWith(".lovableproject-dev.com")) return true;
  if (h === "beta.lovable.dev" || h.endsWith(".beta.lovable.dev")) return true;
  if (new URLSearchParams(window.location.search).get("sw") === "off") return true;
  return false;
}

async function unregisterAppSw() {
  if (!("serviceWorker" in navigator)) return;
  const regs = await navigator.serviceWorker.getRegistrations();
  await Promise.all(
    regs.filter((r) => (r.active ?? r.installing ?? r.waiting)?.scriptURL.endsWith("/sw.js")).map((r) => r.unregister()),
  );
}

export type OfflineState =
  | { status: "unsupported" | "disabled" }
  | { status: "installing" }
  | { status: "ready" }
  | { status: "error"; message: string };

/**
 * Recursos do aplicativo que precisam estar em cache: só bundles gerados pelo build
 * (/assets/...), mesma origem. Scripts injetados pela hospedagem (/~flock.js, /__l5e/...)
 * não fazem parte do app nem do precache e são ignorados.
 */
export function appResourceUrls(doc: Document, origin: string): string[] {
  const raw = [
    ...Array.from(doc.querySelectorAll<HTMLScriptElement>("script[src]")).map((s) => s.src),
    ...Array.from(doc.querySelectorAll<HTMLLinkElement>('link[rel="stylesheet"],link[rel="modulepreload"]')).map((l) => l.href),
  ];
  const out = new Set<string>();
  for (const u of raw) {
    try {
      const url = new URL(u, origin);
      if (url.origin === origin && url.pathname.startsWith("/assets/")) out.add(url.origin + url.pathname);
    } catch {
      /* ignora URL inválida */
    }
  }
  return [...out];
}

/** Verifica de verdade: páginas e todos os bundles do app da página atual estão em cache. */
export async function checkOfflineReady(
  doc: Document = document,
  origin: string = location.origin,
  cacheStorage: CacheStorage | undefined = typeof caches === "undefined" ? undefined : caches,
  hasController: boolean = !!navigator.serviceWorker?.controller,
): Promise<boolean> {
  if (!cacheStorage || !hasController) return false;
  const pages = await cacheStorage.open(PAGES_CACHE);
  for (const p of APP_PAGES) if (!(await pages.match(p))) return false;
  const urls = appResourceUrls(doc, origin);
  if (!urls.length) return false; // sem bundles detectados não há como afirmar "pronto"
  for (const u of urls) if (!(await cacheStorage.match(u, { ignoreSearch: true }))) return false;
  return true;
}

function withTimeout<T>(p: Promise<T>, ms: number, msg: string): Promise<T> {
  return new Promise((res, rej) => {
    const t = setTimeout(() => rej(new Error(msg)), ms);
    p.then((v) => { clearTimeout(t); res(v); }, (e) => { clearTimeout(t); rej(e); });
  });
}

async function warmPages() {
  const cache = await caches.open(PAGES_CACHE);
  for (const p of APP_PAGES) {
    const res = await fetch(p, { cache: "no-store", credentials: "same-origin" });
    if (res.ok) await cache.put(p, res);
  }
}

export async function setupPwa(onState: (s: OfflineState) => void): Promise<void> {
  if (typeof window === "undefined") return;
  if (!("serviceWorker" in navigator)) return onState({ status: "unsupported" });
  if (isRefusedContext()) {
    await unregisterAppSw().catch(() => {});
    return onState({ status: "disabled" });
  }
  onState({ status: "installing" });
  try {
    const { registerSW } = await import("virtual:pwa-register");
    registerSW({ immediate: true });
    await withTimeout(
      navigator.serviceWorker.ready,
      20000,
      "O serviço offline não ativou em 20 s. Recarregue a página com internet; se persistir, o navegador pode estar bloqueando (modo privado ou economia de dados).",
    );
    if (!navigator.serviceWorker.controller) {
      await new Promise<void>((res) => {
        navigator.serviceWorker.addEventListener("controllerchange", () => res(), { once: true });
        setTimeout(res, 8000);
      });
    }
    if (navigator.onLine) await warmPages().catch(() => {});
    // aguarda o precache terminar (até ~60 s) antes de desistir com erro útil
    for (let i = 0; i < 30; i++) {
      if (await checkOfflineReady()) return onState({ status: "ready" });
      await new Promise((r) => setTimeout(r, 2000));
    }
    onState({ status: "error", message: await offlineDiagnosis() });
  } catch (e) {
    onState({ status: "error", message: e instanceof Error ? e.message : String(e) });
  }
}

/** Explica o que falta para o modo offline (para o botão "Verificar de novo"). */
export async function offlineDiagnosis(): Promise<string> {
  if (!navigator.serviceWorker?.controller) return "O serviço offline ainda não controla esta página. Recarregue com internet.";
  const pages = await caches.open(PAGES_CACHE);
  const missingPages: string[] = [];
  for (const p of APP_PAGES) if (!(await pages.match(p))) missingPages.push(p);
  if (missingPages.length) return `Páginas ainda não guardadas: ${missingPages.join(", ")}. Abra o app com internet e tente de novo.`;
  const missing: string[] = [];
  for (const u of appResourceUrls(document, location.origin)) if (!(await caches.match(u, { ignoreSearch: true }))) missing.push(new URL(u).pathname);
  if (missing.length) return `Arquivos do app ainda não guardados (${missing.length}): ${missing.slice(0, 2).join(", ")}. Recarregue com internet.`;
  return "Não foi possível confirmar o cache offline.";
}

