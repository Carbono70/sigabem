import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { hashBlob } from './src/lib/tactile/contract';

// Independent digest oracle. Synthetic bytes; this is not an iOS Blob implementation.
const sizes = [774834, 1048575, 1048576, 1048577, 1152633, 1166448, 1145757, 1114027, 1118748, 24064256];
let checks = 0;
for (const size of sizes) {
  const bytes = new Uint8Array(size);
  let state = 137;
  for (let i = 0; i < size; i++) {
    state ^= state << 13; state ^= state >>> 17; state ^= state << 5;
    bytes[i] = state & 255;
  }
  const expected = createHash('sha256').update(bytes).digest('hex');
  for (const chunkSize of [65537, 1048576, 1200000]) {
    const original = new Blob([bytes], { type: 'image/jpeg' });
    const parts: Blob[] = [];
    for (let offset = 0; offset < size; offset += chunkSize)
      parts.push(original.slice(offset, offset + chunkSize, original.type));
    for (const type of ['', 'image/jpeg']) {
      assert.equal(await hashBlob(new Blob(parts, {type})), expected, `${size}/${chunkSize}/${type}`);
      checks++;
    }
  }
}
console.log(JSON.stringify({passed:true, checks, sizes, runtime:'Node; no physical Safari test', independentOracle:'node:crypto SHA256'}));
