// @vitest-environment node
import { describe, expect, it, vi } from "vitest";
import { strToU8, zipSync } from "fflate";
import { parsePackageFile, sha256Hex } from "../lib/package/importer";
import { publishBundle, releaseRequest, storageUploadUrl, reserveUpload, canPublish, PublishError, type Reservation, type ReleaseRequest } from "../lib/publisher-api";
import { syntheticZip } from "./navigation-fixture";
vi.mock("../lib/repository-config", () => ({ DISTRIBUTION_CLOUD_URL: "https://trusted.example.test", DISTRIBUTION_PUBLISHABLE_KEY: "mock-publishable" }));

const release: ReleaseRequest = { package_id: "pkg-test", package_version: "1.0.0", sha256: "a".repeat(64), bytes: 4, publication_status: "interface_test", map_name: "Teste" };
const reservation: Reservation = { upload_id: "11111111-1111-1111-1111-111111111111", status: "reserved", bucket: "map-distributions-private", object_path: "packages/pkg-test/u-11111111-1111-1111-1111-111111111111.zip", package_id: "pkg-test", package_version: "1.0.0", sha256: "a".repeat(64), bytes: 4, expires_at: "2026-11-05T03:00:00Z", max_bytes: 52428800, content_type: "application/zip", release_sequence: null };
const file = new Blob([new Uint8Array(4)]);
function rpcFetcher(handlers: Record<string, () => Response>) {
  return vi.fn<typeof fetch>(async input => { const name = String(input).split("/rpc/")[1] ?? ""; return handlers[name]?.() ?? new Response("{}", { status: 500 }); });
}

const calls = (f: ReturnType<typeof rpcFetcher>) => f.mock.calls.map(c => String(c[0]).split("/rpc/")[1]);
describe("publisher upload protocol v1 (client side, simulated server)", () => {
  it("success is reported only after finalize; upload uses exact reserved path, no upsert", async () => {
    const fetcher = rpcFetcher({ reserve_distribution_upload: () => Response.json(reservation), finalize_distribution_upload: () => Response.json({ ...reservation, status: "finalized", release_sequence: 4 }) });
    const uploader = vi.fn(async (_url: string, _body: Blob, _token: string, _p: (n: number) => void) => undefined);
    const done = await publishBundle(file, release, "user-jwt", { fetcher, uploader });
    expect(done).toMatchObject({ status: "finalized", release_sequence: 4 });
    expect(uploader.mock.calls[0]?.[0]).toBe("https://trusted.example.test/storage/v1/object/map-distributions-private/packages/pkg-test/u-11111111-1111-1111-1111-111111111111.zip");
    expect(fetcher.mock.calls.map(c => String(c[0]).split("/rpc/")[1])).toEqual(["reserve_distribution_upload", "finalize_distribution_upload"]);
    expect(fetcher.mock.calls[0]?.[1]).toMatchObject({ headers: { Authorization: "Bearer user-jwt", apikey: "mock-publishable" }, redirect: "error", credentials: "omit" });
  });
  it("failed upload abandons own reservation and never reports success", async () => {
    const fetcher = rpcFetcher({ reserve_distribution_upload: () => Response.json(reservation), finalize_distribution_upload: () => Response.json({ message: "object_missing" }, { status: 409 }), abandon_distribution_upload: () => Response.json({ ...reservation, status: "abandoned" }) });
    await expect(publishBundle(file, release, "jwt", { fetcher, uploader: async () => { throw new PublishError("storage_upload_failed", 403); } })).rejects.toThrow();
    expect(fetcher.mock.calls.map(c => String(c[0]).split("/rpc/")[1])).toContain("abandon_distribution_upload");
  });
  it("cancel during upload never finalizes and abandons own reservation", async () => {
    const ctrl = new AbortController();
    const fetcher = rpcFetcher({ reserve_distribution_upload: () => Response.json(reservation), finalize_distribution_upload: () => Response.json({ ...reservation, status: "finalized", release_sequence: 9 }), abandon_distribution_upload: () => Response.json({ ...reservation, status: "abandoned" }) });
    const uploader = async () => { ctrl.abort(); throw new PublishError("upload_cancelled", 0); };
    await expect(publishBundle(file, release, "jwt", { fetcher, uploader, signal: ctrl.signal })).rejects.toMatchObject({ code: "upload_cancelled" });
    expect(calls(fetcher)).toEqual(["reserve_distribution_upload", "abandon_distribution_upload"]);
  });
  it("cancel after upload completed but before finalize starts never finalizes", async () => {
    const ctrl = new AbortController();
    const phases: string[] = [];
    const fetcher = rpcFetcher({ reserve_distribution_upload: () => Response.json(reservation), abandon_distribution_upload: () => Response.json({ ...reservation, status: "abandoned" }) });
    await expect(publishBundle(file, release, "jwt", { fetcher, uploader: async () => { ctrl.abort(); }, signal: ctrl.signal, onPhase: p => phases.push(p) })).rejects.toMatchObject({ code: "upload_cancelled" });
    expect(calls(fetcher)).toEqual(["reserve_distribution_upload", "abandon_distribution_upload"]);
    expect(phases).not.toContain("finalizing");
  });
  it("cancel before upload abandons without uploading", async () => {
    const ctrl = new AbortController();
    const uploader = vi.fn();
    const fetcher = vi.fn<typeof fetch>(async input => { const n = String(input).split("/rpc/")[1]; if (n === "reserve_distribution_upload") { ctrl.abort(); return Response.json(reservation); } return Response.json({ ...reservation, status: "abandoned" }); });
    await expect(publishBundle(file, release, "jwt", { fetcher, uploader, signal: ctrl.signal })).rejects.toMatchObject({ code: "upload_cancelled" });
    expect(uploader).not.toHaveBeenCalled();
    expect(fetcher.mock.calls.map(c => String(c[0]).split("/rpc/")[1])).toEqual(["reserve_distribution_upload", "abandon_distribution_upload"]);
  });
  it("network failure during finalize is reported as uncertain, not as unchanged catalog", async () => {
    const fetcher = vi.fn<typeof fetch>(async input => { const n = String(input).split("/rpc/")[1]; if (n === "reserve_distribution_upload") return Response.json(reservation); if (n === "finalize_distribution_upload") throw new TypeError("Failed to fetch"); return Response.json({}); });
    const err = (await publishBundle(file, release, "jwt", { fetcher, uploader: async () => undefined }).catch(e => e)) as PublishError;
    expect(err).toMatchObject({ code: "finalize_uncertain" });
    expect(err.message).not.toMatch(/Nada foi publicado|não foi alterado/);
    expect(fetcher.mock.calls.map(c => String(c[0]).split("/rpc/")[1])).not.toContain("abandon_distribution_upload");
  });
  it("5xx during finalize is uncertain; definitive 4xx rejection is not", async () => {
    const make = (status: number) => rpcFetcher({ reserve_distribution_upload: () => Response.json(reservation), finalize_distribution_upload: () => Response.json({ message: "object_size_mismatch" }, { status }) });
    await expect(publishBundle(file, release, "jwt", { fetcher: make(503), uploader: async () => undefined })).rejects.toMatchObject({ code: "finalize_uncertain" });
    await expect(publishBundle(file, release, "jwt", { fetcher: make(409), uploader: async () => undefined })).rejects.toMatchObject({ code: "object_size_mismatch" });
  });
  it("repeating the same ZIP after uncertain finalize yields the idempotent receipt", async () => {
    const fetcher = rpcFetcher({ reserve_distribution_upload: () => Response.json({ status: "already_published", package_id: "pkg-test", package_version: "1.0.0", release_sequence: 4, sha256: "a".repeat(64) }) });
    await expect(publishBundle(file, release, "jwt", { fetcher, uploader: vi.fn() })).resolves.toMatchObject({ status: "already_published", release_sequence: 4 });
  });
  it("upload failure then recovery finalize network/500 is uncertain, marks finalizing and never abandons", async () => {
    for (const fail of [() => { throw new TypeError("Failed to fetch"); }, () => Response.json({ message: "boom" }, { status: 500 })]) {
      const phases: string[] = [];
      const fetcher = vi.fn<typeof fetch>(async input => { const n = String(input).split("/rpc/")[1]; if (n === "reserve_distribution_upload") return Response.json(reservation); if (n === "finalize_distribution_upload") return fail(); return Response.json({ ...reservation, status: "abandoned" }); });
      await expect(publishBundle(file, release, "jwt", { fetcher, onPhase: p => phases.push(p), uploader: async () => { throw new PublishError("network_error", 0); } })).rejects.toMatchObject({ code: "finalize_uncertain" });
      expect(phases).toContain("finalizing");
      expect(fetcher.mock.calls.map(c => String(c[0]).split("/rpc/")[1])).not.toContain("abandon_distribution_upload");
    }
  });
  it("unauthorized reservation surfaces the server denial (403) without uploading", async () => {
    const uploader = vi.fn();
    const fetcher = rpcFetcher({ reserve_distribution_upload: () => Response.json({ message: "publisher_not_authorized" }, { status: 403 }) });
    await expect(publishBundle(file, release, "jwt", { fetcher, uploader })).rejects.toMatchObject({ code: "publisher_not_authorized", status: 403 });
    expect(uploader).not.toHaveBeenCalled();
  });
  it("version conflict (409) is not uploaded", async () => {
    const uploader = vi.fn();
    const fetcher = rpcFetcher({ reserve_distribution_upload: () => Response.json({ message: "version_conflict" }, { status: 409 }) });
    await expect(publishBundle(file, release, "jwt", { fetcher, uploader })).rejects.toMatchObject({ code: "version_conflict" });
    expect(uploader).not.toHaveBeenCalled();
  });
  it("already published identical version is idempotent and uploads nothing", async () => {
    const uploader = vi.fn();
    const fetcher = rpcFetcher({ reserve_distribution_upload: () => Response.json({ status: "already_published", package_id: "pkg-test", package_version: "1.0.0", release_sequence: 2, sha256: "a".repeat(64) }) });
    expect(await publishBundle(file, release, "jwt", { fetcher, uploader })).toMatchObject({ status: "already_published" });
    expect(uploader).not.toHaveBeenCalled();
  });
  it("reservation that does not match the validated bundle is refused before upload", async () => {
    const uploader = vi.fn();
    const fetcher = rpcFetcher({ reserve_distribution_upload: () => Response.json({ ...reservation, sha256: "b".repeat(64) }) });
    await expect(publishBundle(file, release, "jwt", { fetcher, uploader })).rejects.toThrow(/não confere/);
    expect(uploader).not.toHaveBeenCalled();
  });
  it("file changed after validation is refused before any request", async () => {
    const fetcher = vi.fn<typeof fetch>();
    await expect(publishBundle(new Blob([new Uint8Array(5)]), release, "jwt", { fetcher })).rejects.toThrow(/alterado/);
    expect(fetcher).not.toHaveBeenCalled();
  });
  it("storage path from server must be inside the private bucket package prefix", () => {
    expect(() => storageUploadUrl({ ...reservation, object_path: "../public/x.zip" })).toThrow();
    expect(() => storageUploadUrl({ ...reservation, bucket: "other" })).toThrow();
  });
  it("can_publish false is a denial", async () => {
    expect(await canPublish("jwt", rpcFetcher({ can_publish_distribution: () => Response.json(false) }))).toBe(false);
  });
  it("invalid file is rejected by the real importer, so nothing reaches release/upload", async () => {
    await expect(parsePackageFile("bad.zip", zipSync({ "manifest.json": strToU8("{}") }))).rejects.toThrow();
  });
  it("release request is derived from the validated ZIP and its real hash", async () => {
    const bytes = await syntheticZip();
    const pkg = await parsePackageFile("ok.zip", bytes);
    const r = releaseRequest(pkg, await sha256Hex(bytes), bytes.length);
    expect(r).toMatchObject({ package_id: pkg.manifest.package_id, package_version: pkg.manifest.package_version, publication_status: pkg.manifest.publication_status, bytes: bytes.length });
    expect(() => releaseRequest(pkg, "x", bytes.length)).toThrow();
    expect(() => releaseRequest(pkg, "a".repeat(64), 256 * 1024 * 1024 + 1)).toThrow(/256 MiB/);
  });
});

it("optional declaration stays outside strict legacy p_release and uses additive reserve", async () => {
  const declaration={manifest_schema_version:1,compatibility:null};
  const fetcher=vi.fn<typeof fetch>(async()=>Response.json(reservation));
  await reserveUpload({...release,declaration},"fixture-token",fetcher);
  expect(String(fetcher.mock.calls[0]?.[0])).toContain("/rpc/reserve_distribution_upload_with_compatibility");
  expect(JSON.parse(String(fetcher.mock.calls[0]?.[1]?.body))).toEqual({p_release:release,p_declaration:declaration});
});

