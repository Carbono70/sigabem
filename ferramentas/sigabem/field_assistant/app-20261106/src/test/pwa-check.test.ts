import { describe, it, expect } from "vitest";
import { appResourceUrls, checkOfflineReady, APP_PAGES, PAGES_CACHE } from "@/lib/pwa";

const ORIGIN = "https://gragoata-campo.lovable.app";

function makeDoc() {
  const doc = document.implementation.createHTMLDocument("t");
  const add = (tag: string, attrs: Record<string, string>) => {
    const el = doc.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
    doc.head.appendChild(el);
  };
  add("script", { src: `${ORIGIN}/assets/index-abc.js` });
  add("link", { rel: "modulepreload", href: `${ORIGIN}/assets/routes-def.js` });
  add("link", { rel: "stylesheet", href: `${ORIGIN}/assets/styles-123.css` });
  add("script", { src: `${ORIGIN}/~flock.js` }); // hospedagem
  add("script", { src: `${ORIGIN}/__l5e/events.59f10ad6d72ea62d.js` }); // hospedagem
  add("script", { src: "https://cdn.example.com/x.js" }); // outra origem
  return doc;
}

function fakeCaches(cached: string[], pagesCached = APP_PAGES): CacheStorage {
  const set = new Set(cached);
  const pages = new Set(pagesCached);
  return {
    open: async (name: string) => ({ match: async (u: string) => (name === PAGES_CACHE && pages.has(u) ? new Response("ok") : undefined) }),
    match: async (u: string) => (set.has(u) ? new Response("ok") : undefined),
  } as unknown as CacheStorage;
}

const bundles = [`${ORIGIN}/assets/index-abc.js`, `${ORIGIN}/assets/routes-def.js`, `${ORIGIN}/assets/styles-123.css`];

describe("checkOfflineReady", () => {
  it("considera só bundles /assets/ do app, ignorando scripts da hospedagem", () => {
    expect(appResourceUrls(makeDoc(), ORIGIN).sort()).toEqual([...bundles].sort());
  });
  it("pronto quando páginas e bundles estão em cache, mesmo com scripts auxiliares fora do cache", async () => {
    expect(await checkOfflineReady(makeDoc(), ORIGIN, fakeCaches(bundles), true)).toBe(true);
  });
  it("não dá falso pronto se faltar um bundle real", async () => {
    expect(await checkOfflineReady(makeDoc(), ORIGIN, fakeCaches(bundles.slice(1)), true)).toBe(false);
  });
  it("não dá pronto se faltar página ou sem service worker controlando", async () => {
    expect(await checkOfflineReady(makeDoc(), ORIGIN, fakeCaches(bundles, ["/"]), true)).toBe(false);
    expect(await checkOfflineReady(makeDoc(), ORIGIN, fakeCaches(bundles), false)).toBe(false);
  });
  it("sem bundles detectados não afirma pronto", async () => {
    const d = document.implementation.createHTMLDocument("t");
    expect(await checkOfflineReady(d, ORIGIN, fakeCaches([]), true)).toBe(false);
  });
});
