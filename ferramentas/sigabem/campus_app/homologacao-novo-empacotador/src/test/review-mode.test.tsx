import { IDBFactory } from "fake-indexeddb";
import { act, cleanup, render, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { strToU8 } from "fflate";
import { Blob as NodeBlob } from "node:buffer";
import { parsePackageFile, createMemoryStore } from "../lib/package/importer";
import { bundleManifest } from "./bundle-fixture";
import { startSession } from "../lib/navigation";
import { acceptPhotos, buildAnnotation, captureReviewContext, PHOTO_LIMITS, reviewAccess, type ReviewAnnotation } from "../lib/review/model";
import { createReviewStore } from "../lib/review/store";

const auth = vi.hoisted(() => ({ listener: undefined as ((e: string, s: unknown) => void) | undefined }));
vi.mock("../lib/repository-config", () => ({ MAP_CATALOG_URL: "sigabem-private-distribution-v1", DISTRIBUTION_CLOUD_URL: "https://repository.example.test", DISTRIBUTION_PUBLISHABLE_KEY: "mock-publishable" }));
vi.mock("../integrations/homologation/client", () => ({ supabase: { auth: {
  onAuthStateChange: (l: typeof auth.listener) => { auth.listener = l; return { data: { subscription: { unsubscribe() {} } } }; },
  signOut: async () => auth.listener?.("SIGNED_OUT", null),
} } }));
vi.mock("../lib/package/idb-store", () => ({ createIdbStore: () => createMemoryStore() }));

beforeEach(() => vi.stubGlobal("indexedDB", new IDBFactory()));
afterEach(() => { cleanup(); vi.unstubAllGlobals(); localStorage.clear(); });

describe("review access rule", () => {
  const base = { userId: "u1", verifiedUserId: "u1", catalogState: "ready" as const, online: true };
  it("login alone (no verified private read) never grants writing", () => {
    expect(reviewAccess({ ...base, verifiedUserId: null })).toBe("read");
    expect(reviewAccess({ ...base, verifiedUserId: "other" })).toBe("read");
    expect(reviewAccess(base)).toBe("write");
  });
  it("logout, denied and expired close everything", () => {
    expect(reviewAccess({ ...base, userId: null })).toBe("none");
    expect(reviewAccess({ ...base, catalogState: "denied" })).toBe("none");
    expect(reviewAccess({ ...base, catalogState: "expired" })).toBe("none");
    expect(reviewAccess({ ...base, catalogState: "signed-out" })).toBe("none");
  });
  it("offline keeps read-only view, never write", () => {
    expect(reviewAccess({ ...base, online: false })).toBe("read");
    expect(reviewAccess({ ...base, catalogState: "offline" })).toBe("read");
  });
});

describe("snapshot", () => {
  it("is immutable, uses only real ids and does not touch the session", async () => {
    const p = await parsePackageFile("m.json", strToU8(JSON.stringify(bundleManifest())));
    const r = p.manifest.routes.find(x => x.id === "grouped")!;
    const s = startSession(p.manifest, "grouped", null, "guidance", "detalhado");
    const before = JSON.stringify(s);
    const ctx = captureReviewContext(p.manifest, r, s, new Set(), new Date("2026-11-06T00:00:00Z"))!;
    expect(ctx.route_id).toBe("grouped"); expect(ctx.consult_index).toBe(s.consultIndex); expect(ctx.confirmed_index).toBe(s.confirmedIndex);
    expect(ctx.instructions.every(i => !("audio_id" in i))).toBe(true); // no audio blobs available -> no ids invented
    expect(Object.isFrozen(ctx)).toBe(true); expect(Object.isFrozen(ctx.instructions[0])).toBe(true);
    expect(() => { (ctx as { route_id: string }).route_id = "x"; }).toThrow();
    expect(JSON.stringify(s)).toBe(before);
    expect(captureReviewContext(p.manifest, r, { ...s, mode: "completo" }, new Set())).toBeNull();
  });
  it("editing keeps the original context", async () => {
    const p = await parsePackageFile("m.json", strToU8(JSON.stringify(bundleManifest())));
    const ctx = captureReviewContext(p.manifest, p.manifest.routes.find(x => x.id === "grouped")!, startSession(p.manifest, "grouped"), new Set())!;
    const a = buildAnnotation({ category: "audio", description: " x ", location_text: "", persistence: "unknown", location: null, photos: [] }, { context: ctx, userId: "u1", id: "a1", now: new Date(1) });
    const other = { ...ctx, route_id: "changed" };
    const b = buildAnnotation({ category: "script", description: "y", location_text: "", persistence: "temporary", location: null, photos: [] }, { previous: a, context: other, userId: "u1", id: "new", now: new Date(2) });
    expect(b.id).toBe("a1"); expect(b.created_at).toBe(a.created_at); expect(b.context.route_id).toBe("grouped"); expect(a.description).toBe("x");
    expect(() => buildAnnotation({ category: "audio", description: "   ", location_text: "", persistence: "unknown", location: null, photos: [] }, { context: ctx, userId: "u1", id: "z", now: new Date() })).toThrow();
  });
  it("photo limits per file, count and total", () => {
    const big = { name: "a.jpg", type: "image/jpeg", size: PHOTO_LIMITS.maxFileBytes + 1 };
    expect(acceptPhotos([], [big, { name: "b.txt", type: "text/plain", size: 1 }, { name: "c.jpg", type: "image/jpeg", size: 10 }])).toEqual({ accepted: [2], errors: [expect.stringMatching(/a.jpg/), expect.stringMatching(/não é uma imagem/)] });
  });
});

const ann = (id: string, user: string, extra: Partial<ReviewAnnotation> = {}): ReviewAnnotation => ({
  id, user_id: user, created_at: "2026-11-06T00:00:00.000Z", updated_at: "2026-11-06T00:00:00.000Z", category: "observation", description: "Degrau solto",
  persistence: "unknown", location_scheme: null, photos: [], context: { package_id: "p", package_version: "1", route_id: "r", route_title: "R", reading_mode: "detalhado", instructions: [{ id: "i1", text: "Siga" }], consult_index: 0, confirmed_index: -1, captured_at: "2026-11-06T00:00:00.000Z" }, ...extra,
});

describe("local IndexedDB store", () => {
  it("saves and restores photos as Blob, isolated per user", async () => {
    const store = createReviewStore();
    const blob = new NodeBlob([new Uint8Array([1, 2, 3])], { type: "image/png" }) as unknown as Blob;
    await store.put(ann("a1", "u1", { photos: [{ id: "f1", name: "f.png", type: "image/png", size: 3, blob }] }));
    await store.put(ann("a2", "u2"));
    const again = createReviewStore();
    const mine = await again.list("u1");
    expect(mine.map(a => a.id)).toEqual(["a1"]);
    expect(new Uint8Array(await mine[0]!.photos[0]!.blob.arrayBuffer())).toEqual(new Uint8Array([1, 2, 3]));
    expect(await again.get("u2", "a1")).toBeNull();
    await again.remove("u2", "a1"); expect(await again.get("u1", "a1")).not.toBeNull();
  });
  it("persistence failure rejects and keeps the previous version", async () => {
    const store = createReviewStore();
    await store.put(ann("a1", "u1"));
    await expect(store.put(ann("a1", "u2", { description: "sobrescrever" }))).rejects.toBeTruthy();
    await expect(store.put(ann("a1", "u1", { description: "   " }))).rejects.toThrow();
    expect((await store.get("u1", "a1"))?.description).toBe("Degrau solto");
  });
});

describe("provider", () => {
  it("defaults to normal mode; denied login cannot enable; logout clears", async () => {
    const { AppStateProvider, useApp } = await import("../lib/app-state");
    let app: ReturnType<typeof useApp> | undefined;
    function Probe() { app = useApp(); return null; }
    let readerAllowed = false;
    vi.stubGlobal("fetch", async (url: string) => (String(url).includes("can_read_distribution") ? Response.json(readerAllowed) : Response.json([])));
    render(<AppStateProvider><Probe /></AppStateProvider>);
    await waitFor(() => expect(app?.ready).toBe(true));
    expect(app!.reviewEnabled).toBe(false); expect(app!.reviewAccess).toBe("none");
    await act(async () => auth.listener?.("SIGNED_IN", { access_token: "t1", user: { id: "u1" } }));
    await waitFor(() => expect(app!.catalogState).toBe("denied"));
    expect(app!.reviewAccess).toBe("none");
    await expect(act(() => app!.enableReviewMode())).rejects.toThrow();
    expect(app!.reviewEnabled).toBe(false);
    readerAllowed = true;
    await act(async () => auth.listener?.("SIGNED_IN", { access_token: "t2", user: { id: "u1" } }));
    await waitFor(() => expect(app!.reviewAccess).toBe("write"));
    expect(app!.reviewEnabled).toBe(false);
    await act(() => app!.enableReviewMode());
    expect(app!.reviewEnabled).toBe(true);
    await act(async () => { await app!.signOutRepository(); });
    expect(app!.reviewEnabled).toBe(false); expect(app!.reviewAccess).toBe("none"); expect(app!.repositoryUserId).toBeNull();
  });
});

