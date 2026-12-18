// @vitest-environment node
import { it, expect, vi } from "vitest";
import { readFileSync } from "node:fs";
import {
  Repository,
  BUCKET,
  REPOSITORY_LIMIT,
  PublicationPending,
  downloadRelease,
  type Release,
  type Declaration,
} from "../lib/tactile/repository";
import { hash, LIMITS, parsePackage, endpoints } from "../lib/tactile/contract";
const origin = "https://test-project.supabase.co",
  path = "packages/11111111-1111-4111-8111-111111111111/22222222-2222-4222-8222-222222222222.zip",
  id = "11111111-1111-4111-8111-111111111111";
const bytes = new Uint8Array(readFileSync("tests/fixtures/tactile/missions-profile-2.zip"));
const declaration: Declaration = {
  package_id: "synthetic-package-v2",
  project_id: "synthetic-tactile-tests",
  title: "Pacote sintético",
  sha256: hash(bytes),
  bytes: bytes.length,
  mission_count: 20,
  module_version: 2,
};
const release: Release = { ...declaration, bucket: BUCKET, object_path: path };
const config = {
  enabled: true,
  origin,
  publishableKey: "sb_publishable_test",
  projectId: "",
  teamId: "",
};
function repo(fetcher: typeof fetch) {
  const r = new Repository(config, fetcher);
  r.session = {
    access_token: "test-only-token",
    expires_at: Date.now() / 1000 + 3600,
    user: { id, email_confirmed_at: "2026-11-05T00:00:00Z" },
  };
  return r;
}
const json = (v: unknown) =>
  new Response(JSON.stringify(v), { headers: { "content-type": "application/json" } });
it("exact reserve upload finalize protocol, retry uncertain confirmation without abandonment", async () => {
  const calls: { url: string; init?: RequestInit }[] = [];
  let finalizes = 0;
  const fetcher = vi.fn(async (url: unknown, init?: RequestInit) => {
    calls.push({ url: String(url), ...(init ? { init } : {}) });
    if (String(url).endsWith("reserve_tactile_upload")) {
      expect(JSON.parse(String(init?.body))).toEqual({ p_release: declaration });
      return json({
        ...release,
        status: "reserved",
        upload_id: id,
        expires_at: new Date(Date.now() + 1800000).toISOString(),
      });
    }
    if (String(url).endsWith("finalize_tactile_upload")) {
      expect(JSON.parse(String(init?.body))).toEqual({ p_upload_id: id });
      if (++finalizes === 1) throw Error("timeout");
      return json({
        status: "finalized",
        package_id: declaration.package_id,
        sha256: declaration.sha256,
        bytes: declaration.bytes,
      });
    }
    expect(String(url)).toBe(`${origin}/storage/v1/object/${BUCKET}/${path}`);
    expect(init?.method).toBe("POST");
    expect((init?.headers as Record<string, string>)["x-upsert"]).toBe("false");
    expect((init?.headers as Record<string, string>)["Content-Type"]).toBe("application/zip");
    return new Response(null, { status: 200 });
  }) as typeof fetch;
  expect((await repo(fetcher).publishMissions(new Blob([bytes]))).status).toBe("finalized");
  expect(finalizes).toBe(2);
  expect(calls.some((v) => v.url.includes("abandon"))).toBe(false);
  expect(calls).toHaveLength(4);
});
it("already published is idempotent and never reuploads", async () => {
  const f = vi.fn(async () =>
    json({
      status: "already_published",
      package_id: declaration.package_id,
      sha256: declaration.sha256,
      bytes: declaration.bytes,
    }),
  ) as typeof fetch;
  expect((await repo(f).publishMissions(new Blob([bytes]))).status).toBe("already_published");
  expect(f).toHaveBeenCalledTimes(1);
});
it("mismatching reservation is rejected before upload", async () => {
  const f = vi.fn(async () =>
    json({
      ...release,
      bytes: 1,
      status: "reserved",
      upload_id: id,
      expires_at: new Date(Date.now() + 1800000).toISOString(),
    }),
  ) as typeof fetch;
  await expect(repo(f).publishMissions(new Blob([bytes]))).rejects.toThrow("Reserva divergente");
  expect(f).toHaveBeenCalledTimes(1);
});
it("failed upload abandons its own reservation; uncertain finalize exposes recovery identity", async () => {
  let abandon = 0;
  const f = vi.fn(async (url: unknown) => {
    if (String(url).endsWith("reserve_tactile_upload"))
      return json({
        ...release,
        status: "reserved",
        upload_id: id,
        expires_at: new Date(Date.now() + 1800000).toISOString(),
      });
    if (String(url).endsWith("abandon_tactile_upload")) {
      abandon++;
      return json({ status: "abandoned" });
    }
    return new Response(null, { status: 500 });
  }) as typeof fetch;
  await expect(repo(f).publishMissions(new Blob([bytes]))).rejects.toThrow("Upload");
  expect(abandon).toBe(1);
  const g = vi.fn(async (url: unknown) =>
    String(url).endsWith("reserve_tactile_upload")
      ? json({
          ...release,
          status: "reserved",
          upload_id: id,
          expires_at: new Date(Date.now() + 1800000).toISOString(),
        })
      : String(url).includes("/storage/")
        ? new Response()
        : new Response(null, { status: 500 }),
  ) as typeof fetch;
  await expect(repo(g).publishMissions(new Blob([bytes]))).rejects.toBeInstanceOf(
    PublicationPending,
  );
});
it("catalog exact empty body; signing path native prefix; no import performed on verified download", async () => {
  const f = vi.fn(async (url: unknown, init?: RequestInit) => {
    if (String(url).endsWith("list_tactile_packages")) {
      expect(JSON.parse(String(init?.body))).toEqual({});
      return json([release]);
    }
    if (init?.method === "POST") {
      expect(String(url)).toBe(`${origin}/storage/v1/object/sign/${BUCKET}/${path}`);
      expect(JSON.parse(String(init.body))).toEqual({ expiresIn: 120 });
      return json({ signedURL: `/object/sign/${BUCKET}/${path}?token=test-signature` });
    }
    expect(init?.headers).toBeUndefined();
    expect(init?.redirect).toBe("error");
    return new Response(bytes);
  }) as typeof fetch;
  const r = repo(f);
  expect(await r.list()).toHaveLength(1);
  expect((await r.download(release, new AbortController().signal, () => {})).missions).toHaveLength(
    20,
  );
});
it("50 MiB repository only; results retain 200 MiB; expiry requires sign-in and no refresh", async () => {
  expect(REPOSITORY_LIMIT).toBe(52428800);
  expect(LIMITS.zip).toBe(209715200);
  const f = vi.fn() as typeof fetch,
    r = repo(f);
  r.session = { access_token: "test", expires_at: 1, user: { id } };
  await expect(r.list()).rejects.toThrow("Sessão expirada");
  expect(r.session).toBeNull();
  expect(f).not.toHaveBeenCalled();
});
it("logout clears in-memory session even on network failure; new client never restores credentials", async () => {
  const f = vi.fn(async () => {
      throw Error("offline");
    }) as typeof fetch,
    r = repo(f);
  await r.logout();
  expect(r.session).toBeNull();
  const next = new Repository(config, f);
  await next.restore();
  expect(next.session).toBeNull();
});
it("download rejects catalog title/count mismatch and abort during stream", async () => {
  const f = vi.fn(async () => new Response(bytes)) as typeof fetch;
  for (const change of [{ title: "wrong" }, { mission_count: 1 }])
    await expect(
      downloadRelease(
        { ...release, ...change },
        `${origin}/storage/v1/object/sign/${BUCKET}/${path}?token=test`,
        origin,
        new AbortController().signal,
        () => {},
        f,
      ),
    ).rejects.toThrow("catálogo");
  const abort = new AbortController();
  const stream = new ReadableStream({
    start(c) {
      c.enqueue(bytes.slice(0, 8));
    },
  });
  const g = vi.fn(async () => new Response(stream)) as typeof fetch;
  await expect(
    downloadRelease(
      release,
      `${origin}/storage/v1/object/sign/${BUCKET}/${path}?token=test`,
      origin,
      abort.signal,
      () => abort.abort(),
      g,
    ),
  ).rejects.toThrow();
});
it("B-A context descriptions remain geometric A/B, unlike walking alerts", async () => {
  const m = (await parsePackage(bytes)).missions[0];
  if (!m || !m.segments[0]) throw Error("fixture");
  expect(endpoints(m, m.segments[0]).start).toBe("B");
  expect(endpoints(m, m.segments[0]).startDescription).toBe("Marco B sintético");
  expect(endpoints(m, m.segments[0]).endDescription).toBe("Marco A sintético");
});
it("unconfirmed Auth and unauthorized RPC never grant repository access", async () => {
  const unconfirmed = vi.fn(async () => json({access_token:"test-only",expires_in:3600,user:{id,email_confirmed_at:null}})) as typeof fetch;
  const r = new Repository(config,unconfirmed);
  await expect(r.signIn("synthetic@example.test","synthetic-test-only")).rejects.toThrow("Confirme");
  expect(r.session).toBeNull();
  const denied = vi.fn(async () => new Response(null,{status:403})) as typeof fetch;
  await expect(repo(denied).list()).rejects.toThrow("não autorizada");
});
it("expired reservation and secret keys fail before object upload",async()=>{
  const expired=vi.fn(async()=>json({...release,status:"reserved",upload_id:id,expires_at:"2020-01-01T00:00:00Z"})) as typeof fetch;
  await expect(repo(expired).publishMissions(new Blob([bytes]))).rejects.toThrow("Reserva expirada");
  expect(expired).toHaveBeenCalledTimes(1);
  const f=vi.fn() as typeof fetch;
  await expect(new Repository({...config,publishableKey:"sb_secret_test"},f).signIn("synthetic@example.test","test-only")).rejects.toThrow("publicável");
  expect(f).not.toHaveBeenCalled();
});

