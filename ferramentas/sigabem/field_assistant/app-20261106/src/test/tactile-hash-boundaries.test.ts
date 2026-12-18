// @vitest-environment node
import { webcrypto } from "node:crypto";
import { expect, it } from "vitest";
import { hashBlob } from "../lib/tactile/contract";

// Non-uniform bytes: a repeating/zero fixture can hide wrong offsets or parts.
export function sampleBytes(size: number) {
  const bytes = new Uint8Array(size);
  let state = 0x12345678;
  for (let i = 0; i < size; i++) {
    state ^= state << 13; state ^= state >>> 17; state ^= state << 5;
    bytes[i] = state & 255;
  }
  return bytes;
}
const sizes = [774834, 1048575, 1048576, 1048577, 1152633, 1166448, 1145757, 1114027, 1118748, 24064256];
it.each(sizes)("SHA256 independently matches WebCrypto for %i non-uniform bytes and varied Blob boundaries", async size => {
  const bytes = sampleBytes(size);
  const expected = Buffer.from(await webcrypto.subtle.digest("SHA-256", bytes)).toString("hex");
  for (const boundary of [65537, 1048575, 1048576, 1048577]) {
    const parts: Blob[] = [];
    for (let p = 0; p < size; p += boundary) parts.push(new Blob([bytes.slice(p, p + boundary)]));
    const multipart = new Blob(parts);
    expect(await hashBlob(multipart)).toBe(expected);
    // A nonzero outer slice offset exercises Blob-backed views too.
    expect(await hashBlob(new Blob([new Uint8Array(17), multipart, new Uint8Array(9)]).slice(17, 17 + size))).toBe(expected);
  }
}, 30000);
