// @vitest-environment node
import { zipSync } from "fflate";
import { describe, expect, it, vi } from "vitest";
import { resolveAudioReference } from "../lib/package/audio-playlists";
import { APP_VERSION } from "../lib/package/compatibility";
import { transitionFixture } from "./guidance-fixture";
import { syntheticManifest } from "./navigation-fixture";
import { createMemoryStore, importPackage, LIMITS, parsePackageFile, preflightPackageFileSize, verifyStoredPackage } from "../lib/package/importer";
import { validateManifest } from "../lib/package/schema";
import type { Manifest } from "../lib/package/schema";
import type { NavigationText } from "../lib/package/navigation-texts";
import { encode, hashText, playlistFixture, playlistZip, wav } from "./playlist-fixture";

describe("recorded audio playlists v1 (synthetic fixtures)", () => {
  it("reconstructs exact newlines/tabs/spaces, resolves repeats and reverifies physical bytes only", async () => {
    const m = await playlistFixture();
    const frozen = JSON.stringify(m);
    expect(validateManifest(m).ok).toBe(true);
    expect(JSON.stringify(m)).toBe(frozen);
    const p = await parsePackageFile("playlist.zip", await playlistZip(m));
    expect(p.audioVerifiedCount).toBe(2);
    expect(Object.keys(p.audio).sort()).toEqual(["clip-a", "clip-b"]);
    expect(p.audio["playlist-main"]).toBeUndefined();
    expect(resolveAudioReference(m, "playlist-main", p.audio)?.clips.map(clip => clip.id)).toEqual(["clip-a", "clip-b", "clip-a"]);
    expect(resolveAudioReference(m, "clip-a", p.audio)?.clips).toHaveLength(1);
    const missing = { ...p.audio }; delete missing["clip-b"];
    expect(resolveAudioReference(m, "playlist-main", missing)).toBeUndefined();
    await expect(verifyStoredPackage(p)).resolves.toBeUndefined();
    expect(APP_VERSION).toBe("0.25.0");
  });

  it("accepts repeated valid compositions without an arbitrary occurrence cap", async () => {
    const m = await playlistFixture();
    m.audio[0]!.text = "xy";
    m.audio[0]!.text_hash = await hashText("xy");
    const text = "xy".repeat(4096);
    m.audio_playlists!.entries = [{
      id: "playlist-main", text, text_hash: await hashText(text), duration_seconds: 30 * 4096,
      parts: Array.from({ length: 4096 }, () => ({ audio_id: "clip-a", separator_after: "" })),
    }];
    expect(validateManifest(m).ok).toBe(true);
  });

  it("rejects a huge repeated mismatch without allocating its two-GiB expanded product", async () => {
    const m = await playlistFixture();
    m.audio[0]!.text = "x".repeat(512 * 1024);
    m.audio_playlists!.entries = [{
      id: "playlist-main", text: "", text_hash: "0".repeat(64), duration_seconds: 30 * 4096,
      parts: Array.from({ length: 4096 }, () => ({ audio_id: "clip-a", separator_after: "" })),
    }];
    const result = validateManifest(m);
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.errors).toContain("audio_playlists: entries[0]: texto não corresponde exatamente aos clipes e separadores.");
  });

  it.each(["x", "\u00a0", " \n x"])("rejects non-whitespace separator %j", async separator => {
    const m = await playlistFixture();
    m.audio_playlists!.entries[0]!.parts[0]!.separator_after = separator;
    expect(validateManifest(m).ok).toBe(false);
  });

  it("requires separator, exact reconstruction and actual UTF-8 playlist hash", async () => {
    const missing = await playlistFixture();
    delete (missing.audio_playlists!.entries[0]!.parts[0]! as { separator_after?: string }).separator_after;
    expect(validateManifest(missing).ok).toBe(false);
    const mismatch = await playlistFixture();
    mismatch.audio_playlists!.entries[0]!.text += " ";
    expect(validateManifest(mismatch).ok).toBe(false);
    const hash = await playlistFixture();
    hash.audio_playlists!.entries[0]!.text_hash = "f".repeat(64);
    await expect(parsePackageFile("hash.zip", await playlistZip(hash))).rejects.toThrow(/playlist/);
  });

  it("rejects missing physical clips, nested playlists and globally duplicate IDs", async () => {
    const missing = await playlistFixture();
    missing.audio_playlists!.entries[0]!.parts[0]!.audio_id = "absent";
    expect(validateManifest(missing).ok).toBe(false);
    const nested = await playlistFixture();
    const first = nested.audio_playlists!.entries[0]!;
    nested.audio_playlists!.entries.push({ ...first, id: "playlist-nested", parts: [{ audio_id: first.id, separator_after: "" }] });
    expect(validateManifest(nested).ok).toBe(false);
    const collision = await playlistFixture();
    collision.audio_playlists!.entries[0]!.id = "clip-a";
    expect(validateManifest(collision).ok).toBe(false);
    const duplicate = await playlistFixture();
    duplicate.audio_playlists!.entries.push(structuredClone(duplicate.audio_playlists!.entries[0]!));
    expect(validateManifest(duplicate).ok).toBe(false);
  });

  it("accepts exactly 0.05 s tolerance and rejects beyond it or missing physical durations", async () => {
    const edge = await playlistFixture();
    edge.audio_playlists!.entries[0]!.duration_seconds = 89.95;
    expect(validateManifest(edge).ok).toBe(true);
    const beyond = await playlistFixture();
    beyond.audio_playlists!.entries[0]!.duration_seconds = 89.950001;
    expect(validateManifest(beyond).ok).toBe(false);
    for (const duration of [undefined, 0, -1, NaN, Infinity]) {
      const bad = await playlistFixture();
      if (duration === undefined) delete bad.audio[0]!.duration_seconds;
      else bad.audio[0]!.duration_seconds = duration;
      expect(validateManifest(bad).ok).toBe(false);
      const badPlaylist = await playlistFixture();
      if (duration === undefined) delete (badPlaylist.audio_playlists!.entries[0]! as { duration_seconds?: number }).duration_seconds;
      else badPlaylist.audio_playlists!.entries[0]!.duration_seconds = duration;
      expect(validateManifest(badPlaylist).ok).toBe(false);
    }
  });

  it.each([1.55, 1.45])("accepts the inclusive floating-point boundary at declared duration %s", async declared => {
    const m = await playlistFixture();
    m.audio[0]!.duration_seconds = 1.5;
    m.audio_playlists!.entries[0] = {
      ...m.audio_playlists!.entries[0]!,
      text: m.audio[0]!.text!, text_hash: m.audio[0]!.text_hash,
      duration_seconds: declared,
      parts: [{ audio_id: "clip-a", separator_after: "" }],
    };
    expect(validateManifest(m).ok).toBe(true);
  });

  it.each([1.550001, 1.449999])("rejects a 0.050001 s duration difference at declared duration %s", async declared => {
    const m = await playlistFixture();
    m.audio[0]!.duration_seconds = 1.5;
    m.audio_playlists!.entries[0] = {
      ...m.audio_playlists!.entries[0]!,
      text: m.audio[0]!.text!, text_hash: m.audio[0]!.text_hash,
      duration_seconds: declared,
      parts: [{ audio_id: "clip-a", separator_after: "" }],
    };
    expect(validateManifest(m).ok).toBe(false);
  });

  it("filters and indexes audio descriptors once per validation and rebuilds after input mutation", async () => {
    const m = await playlistFixture();
    let filterCalls = 0;
    m.audio = new Proxy(m.audio, {
      get(target, property, receiver) {
        if (property === "filter") filterCalls++;
        return Reflect.get(target, property, receiver);
      },
    });
    expect(validateManifest(m).ok).toBe(true);
    expect(filterCalls).toBe(1);
    m.audio.push({ ...m.audio[0]!, id: "clip-new", path: "audio/new.wav" });
    m.instructions[0]!.audio_id = "clip-new";
    expect(validateManifest(m).ok).toBe(true);
    m.instructions[0]!.audio_id = "missing-after-mutation";
    expect(validateManifest(m).ok).toBe(false);
  });

  it("requires the feature and 0.17.1, rejects declarations without data, and keeps clip-only packages", async () => {
    const noFeature = await playlistFixture();
    noFeature.compatibility!.required_features = [];
    expect(validateManifest(noFeature).ok).toBe(false);
    const oldMinimum = await playlistFixture();
    oldMinimum.compatibility!.min_app_version = "0.17.0";
    expect(validateManifest(oldMinimum).ok).toBe(false);
    const noData = await playlistFixture();
    delete noData.audio_playlists;
    expect(validateManifest(noData).ok).toBe(false);
    const legacy = syntheticManifest();
    legacy.instructions.forEach(instruction => { delete instruction.audio_id; });
    expect(validateManifest(legacy).ok).toBe(true);
    await expect(parsePackageFile("legacy.json", encode(JSON.stringify(legacy)))).resolves.toMatchObject({ audioVerifiedCount: 0 });
  });

  it("accepts playlists in route, section, instruction and versioned narrative bindings", async () => {
    const m = await playlistFixture();
    const playlist = m.audio_playlists!.entries[0]!;
    const entry: NavigationText = {
      id: "narrative", revision: 1, target_type: "route", target_id: m.routes[0]!.id, purpose: "journey_overview",
      support_profile: "visual", language: "pt-BR", text: playlist.text, text_hash: playlist.text_hash,
      orientation_basis: "synthetic-test", review_status: "approved", fact_check_status: "confirmed",
      conditions: [], evidence_refs: [], source_refs: [], review_notes: [], reviewed_by: "Synthetic test", reviewed_at: "2026-11-16T00:00:00Z", audio_id: playlist.id,
    };
    m.navigation_texts = { contract_version: "navigation-texts-v1", schema_version: 1, entries: [entry], bindings: [{ route_id: m.routes[0]!.id, purpose: "journey_overview", text_id: entry.id }] };
    m.compatibility!.required_features.push("navigation-texts-v1");
    expect(validateManifest(m).ok).toBe(true);
    entry.text = "different";
    expect(validateManifest(m).ok).toBe(false);
  });

  it("accepts a playlist for an operational transition instruction", async () => {
    const m = await transitionFixture();
    const text = "Orientação sintética.";
    m.audio = [{ id: "clip-a", path: "audio/a.wav", text, text_hash: await hashText(text), sha256: "0".repeat(64), duration_seconds: 1 }];
    m.audio_playlists = { contract_version: "recorded-audio-playlists-v1", schema_version: 1, entries: [{ id: "playlist-main", text, text_hash: await hashText(text), duration_seconds: 1, parts: [{ audio_id: "clip-a", separator_after: "" }] }] };
    m.instructions.forEach(instruction => { instruction.audio_id = "playlist-main"; });
    m.compatibility = { app_id: "sigabem", min_app_version: "0.17.1", required_features: ["guidance-transitions-v1", "recorded-audio-playlists-v1"] };
    expect(validateManifest(m).ok).toBe(true);
  });

  it("keeps the old package on tampered replacement and rejects altered stored playlists or bytes", async () => {
    const store = createMemoryStore();
    const good = await parsePackageFile("good.zip", await playlistZip(await playlistFixture()));
    await store.commit(good);
    const tampered = await playlistFixture();
    tampered.package_version = "tampered";
    const files = { "manifest.json": encode(JSON.stringify(tampered)), "audio/a.wav": wav(), "audio/b.wav": wav() };
    files["audio/a.wav"][0] = 0;
    await expect(importPackage(store, "bad.zip", zipSync(files), { navigationActive: false })).rejects.toThrow();
    expect(await store.getActive()).toBe(good);
    const badPlaylist = structuredClone(good);
    badPlaylist.manifest.audio_playlists!.entries[0]!.duration_seconds = 1;
    await expect(verifyStoredPackage(badPlaylist)).rejects.toThrow(/0,05/);
    const badBytes = structuredClone(good);
    badBytes.audio["clip-a"] = new Blob([new Uint8Array(44)]);
    await expect(verifyStoredPackage(badBytes)).rejects.toThrow(/Integridade|Formato/);
    const fabricated = structuredClone(good);
    fabricated.audio["playlist-main"] = new Blob([wav()]);
    await expect(verifyStoredPackage(fabricated)).rejects.toThrow(/somente clipes físicos/);
  });

  it("does not silently downgrade a playlist-only JSON manifest", async () => {
    await expect(parsePackageFile("playlist.json", encode(JSON.stringify(await playlistFixture())))).rejects.toThrow(/ZIP/);
  });

  it("preflights oversize File.size before arrayBuffer", async () => {
    const file = new File(["small"], "oversize.zip");
    Object.defineProperty(file, "size", { value: LIMITS.maxCompressedBytes + 1 });
    const read = vi.spyOn(file, "arrayBuffer");
    expect(() => preflightPackageFileSize(file.size)).toThrow("Arquivo acima de 256 MiB.");
    expect(read).not.toHaveBeenCalled();
    expect(() => preflightPackageFileSize(LIMITS.maxCompressedBytes)).not.toThrow();
  });
});

