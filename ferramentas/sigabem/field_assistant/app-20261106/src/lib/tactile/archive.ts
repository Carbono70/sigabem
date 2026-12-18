import { Zip, ZipPassThrough, strToU8 } from "fflate";
import { hashBlob, LIMITS, hash } from "./contract";
export async function buildArchive(
  files: { name: string; blob: Blob }[],
  manifest: Record<string, unknown>,
) {
  const expanded = files.reduce((s, f) => s + f.blob.size, 0);
  if (expanded > LIMITS.expanded) throw Error("Conteúdo excede 256 MiB; originais preservados");
  const checksums: Record<string, string> = {};
  for (const f of files) checksums[f.name] = await hashBlob(f.blob);
  const manifestBlob = new Blob([strToU8(JSON.stringify({ ...manifest, checksums }))]);
  const parts: Blob[] = [];
  let size = 0;
  const zip = new Zip((err, data) => {
    if (err) throw err;
    size += data.byteLength;
    if (size > LIMITS.zip)
      throw Error("ZIP excede 200 MiB; sem multipartes nesta versão. Originais preservados");
    parts.push(new Blob([data as BlobPart]));
  });
  for (const f of [{ name: "manifest.json", blob: manifestBlob }, ...files]) {
    const member = new ZipPassThrough(f.name);
    zip.add(member);
    for (let offset = 0; offset < f.blob.size; offset += 1024 * 1024) {
      member.push(
        new Uint8Array(await f.blob.slice(offset, offset + 1024 * 1024).arrayBuffer()),
        false,
      );
    }
    member.push(new Uint8Array(), true);
  }
  zip.end();
  const blob = new Blob(parts, { type: "application/zip" });
  const digest = await hashBlob(blob);
  return {
    blob,
    hash: digest,
    checksums,
    manifest_hash: hash(new Uint8Array(await manifestBlob.arrayBuffer())),
  };
}

