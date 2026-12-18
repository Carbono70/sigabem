// @vitest-environment node
import { describe, expect, it, vi } from "vitest";
import { validatorAllows, DISTRIBUTION_ORIGINS } from "../lib/distribution-access";
import { nativeRequest, privateDownload, privateCatalog } from "../lib/distribution-api";
import { downloadRelease } from "../lib/package/repository";
import { sha256Hex } from "../lib/package/importer";
import { syntheticZip } from "./navigation-fixture";
vi.mock("../lib/repository-config", () => ({ DISTRIBUTION_CLOUD_URL: "https://trusted.example.test", DISTRIBUTION_PUBLISHABLE_KEY: "mock-publishable" }));
describe("private distribution approval", () => {
  const user = { id: "validator", email: "approved@example.test", email_confirmed_at: "2026-11-04" };
  const row = { user_id: null, email: user.email, active: true };
  it("empty allowlist never authorizes signup", () => expect(validatorAllows(user, [])).toBe(false));
  it("verified approved email is allowed", () => expect(validatorAllows(user, [row])).toBe(true));
  it("unverified email is rejected", () => expect(validatorAllows({ ...user, email_confirmed_at: null }, [row])).toBe(false));
  it("revoked validator is rejected", () => expect(validatorAllows(user, [{ ...row, active: false }])).toBe(false));
  it("different registered user is rejected", () => expect(validatorAllows({ ...user, email: "other@example.test" }, [row])).toBe(false));
  it("explicit user ID is allowed independently of email", () => expect(validatorAllows({ id: "validator" }, [{ user_id: "validator", email: null, active: true }])).toBe(true));
  it("static local and preview origins are explicitly included", () => {
    expect(DISTRIBUTION_ORIGINS).toContain("http://127.0.0.1:4173"); expect(DISTRIBUTION_ORIGINS).not.toContain("https://attacker.example.test");
  });
  it.each([401, 403])("access failure %s is explicit", async status => {
    await expect(nativeRequest("/rest/v1/distribution_releases", "mock-jwt", undefined, undefined, async () => new Response(null, { status }))).rejects.toMatchObject({ status });
  });
  it("JWT only goes to native configured origin and redirect is blocked", async () => {
    const fetcher = vi.fn<typeof fetch>(async () => Response.json({ expires_in: 300 }));
    await nativeRequest("/rest/v1/rpc/can_read_distribution", "mock-jwt", {}, undefined, fetcher);
    expect(fetcher.mock.calls[0]?.[0]).toBe("https://trusted.example.test/rest/v1/rpc/can_read_distribution");
    expect(fetcher.mock.calls[0]?.[1]).toMatchObject({ redirect: "error", cache: "no-store", credentials: "omit", headers: { Authorization: "Bearer mock-jwt", apikey: "mock-publishable" }, body: '{}' });
  });
  it("false approval is an explicit denied state, not an empty successful catalog", async () => {
    await expect(privateCatalog("mock-jwt", undefined, async () => Response.json(false))).rejects.toMatchObject({ status: 403 });
  });
  it.each(["https://attacker.example.test/storage/v1/object/sign/map-distributions-private/one", "http://trusted.example.test/storage/v1/object/sign/map-distributions-private/one", "https://trusted.example.test/storage/v1/object/sign/other/one", "https://trusted.example.test/storage/v1/object/sign/map-distributions-private/one#fragment"])("rejects untrusted signature %s before ZIP fetch", async url => {
    const row = { package_id: "synthetic-regression", package_version: "7", map_name: "synthetic", publication_status: "lab", description: "", bytes: 12, sha256: "0".repeat(64), release_sequence: 1, object_path: "packages/synthetic/one.zip" };
    const fetcher = vi.fn<typeof fetch>().mockResolvedValueOnce(Response.json(true)).mockResolvedValueOnce(Response.json([row])).mockResolvedValueOnce(Response.json({ signedURL: url }));
    await expect(privateDownload({ ...row, url: "https://trusted.example.test/file", release_id: "synthetic-regression:1" }, "mock-jwt", { fetcher })).rejects.toThrow("Origem");
    expect(fetcher).toHaveBeenCalledTimes(3);
  });
  it("native signing requests 300 seconds and ZIP receives no auth headers", async () => {
    const bytes = await syntheticZip(); const row = { package_id: "synthetic-regression", package_version: "7", map_name: "synthetic", publication_status: "lab", description: "", bytes: bytes.length, sha256: await sha256Hex(bytes), release_sequence: 1, object_path: "packages/synthetic/one.zip" };
    const fetcher = vi.fn<typeof fetch>().mockResolvedValueOnce(Response.json(true)).mockResolvedValueOnce(Response.json([row])).mockResolvedValueOnce(Response.json({ signedURL: "/object/sign/map-distributions-private/packages/synthetic/one.zip?token=temporary" })).mockResolvedValueOnce(new Response(bytes));
    const pkg = await privateDownload({ ...row, url: "https://trusted.example.test/file", release_id: "synthetic-regression:1" }, "mock-jwt", { fetcher });
    expect(fetcher.mock.calls[2]?.[1]?.body).toBe('{"expiresIn":300}');
    expect(fetcher.mock.calls[3]?.[1]).not.toHaveProperty("headers");
    expect(JSON.stringify(pkg.distribution)).not.toContain("temporary");
  });
  it("signed download has no JWT and persists only stable source receipt", async () => {
    const bytes = await syntheticZip(); const fetcher = vi.fn<typeof fetch>(async () => new Response(bytes));
    const pkg = await downloadRelease({ package_id: "synthetic-regression", package_version: "7", map_name: "synthetic", publication_status: "lab", description: "", bytes: bytes.length, sha256: await sha256Hex(bytes), release_sequence: 1, url: "https://storage.example.test/file?token=temporary" }, "sigabem-private-distribution-v1", { sourceId: "sigabem-private-distribution-v1", fetcher });
    expect(fetcher.mock.calls[0]?.[1]).not.toHaveProperty("headers.Authorization");
    expect(JSON.stringify(pkg.distribution)).not.toContain("temporary"); expect(pkg.distribution?.sourceId).toBe("sigabem-private-distribution-v1");
  });
});

