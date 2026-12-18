import { Inflate } from "fflate";
import { isSafeEntryPath } from "./schema";
import { LIMITS } from "./limits";

export interface ZipEntry { name: string; size: number; compressed: number; start: number; method: number; crc: number }
const fail = (message: string): never => { throw new Error(message); };
export const yieldImport = () => new Promise<void>(resolve => setTimeout(resolve, 0));

/** One budget per operation, not one timer per chunk/file. No promise below budget. */
export function createImportBudget(signal?: AbortSignal): () => Promise<void> | undefined {
  let started = performance.now();
  return () => {
    signal?.throwIfAborted();
    if (performance.now() - started < 12) return;
    return yieldImport().then(() => { signal?.throwIfAborted(); started = performance.now(); });
  };
}

/** Preflight ALL entries before allocating any expanded data. Classic single-volume ZIP only. */
export function inspectZip(bytes: Uint8Array): { entries: ZipEntry[]; expanded: number } {
  if (bytes.length > LIMITS.maxCompressedBytes) fail("ZIP acima de 256 MiB.");
  const v = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const u16 = (o: number) => o >= 0 && o + 2 <= bytes.length ? v.getUint16(o, true) : fail("ZIP truncado.");
  const u32 = (o: number) => o >= 0 && o + 4 <= bytes.length ? v.getUint32(o, true) : fail("ZIP truncado.");
  let end = bytes.length - 22;
  while (end >= Math.max(0, bytes.length - 65557) && (u32(end) !== 0x06054b50 || end + 22 + u16(end + 20) !== bytes.length)) end--;
  if (end < Math.max(0, bytes.length - 65557)) fail("ZIP sem diretório final válido.");
  const count = u16(end + 10), cdSize = u32(end + 12), cdStart = u32(end + 16);
  if (u16(end + 4) || u16(end + 6) || u16(end + 8) !== count || count === 65535 || cdStart + cdSize !== end) fail("ZIP multipart/ZIP64 não suportado.");
  if (count > LIMITS.maxEntries) fail("ZIP com mais de 5000 entradas.");
  let o = cdStart, expanded = 0;
  const entries: ZipEntry[] = [], names = new Set<string>(), ranges: [number, number][] = [];
  for (let i = 0; i < count; i++) {
    if (u32(o) !== 0x02014b50 || o + 46 > end) fail("Diretório ZIP inválido.");
    const flags = u16(o + 8), method = u16(o + 10), crc = u32(o + 16), compressed = u32(o + 20), size = u32(o + 24);
    const nl = u16(o + 28), extra = u16(o + 30), comment = u16(o + 32), local = u32(o + 42);
    if (o + 46 + nl + extra + comment > end || u16(o + 34) || flags & 1 || ![0,8].includes(method)) fail("ZIP não suportado ou truncado.");
    const nameBytes = bytes.subarray(o + 46, o + 46 + nl);
    const name = new TextDecoder("utf-8", { fatal: true }).decode(nameBytes);
    if (!isSafeEntryPath(name)) fail(`Caminho perigoso no ZIP: "${name}".`);
    if (names.has(name)) fail(`Entrada duplicada no ZIP: "${name}".`);
    names.add(name); expanded += size;
    if (expanded > LIMITS.maxExpandedBytes) fail("Conteúdo declarado acima de 512 MiB.");
    if (u32(local) !== 0x04034b50 || u16(local + 6) !== flags || u16(local + 8) !== method) fail("Cabeçalho local ZIP incoerente.");
    const lnl = u16(local + 26), lextra = u16(local + 28), start = local + 30 + lnl + lextra;
    if (lnl !== nl || start + compressed > cdStart || nameBytes.some((b,j) => b !== bytes[local + 30 + j])) fail("Entrada ZIP truncada ou incoerente.");
    if (!(flags & 8) && (u32(local + 18) !== compressed || u32(local + 22) !== size || u32(local + 14) !== crc)) fail("Tamanhos ZIP incoerentes.");
    if (method === 0 && compressed !== size) fail("Tamanho ZIP armazenado incoerente.");
    ranges.push([local, start + compressed]); entries.push({ name, size, compressed, start, method, crc });
    o += 46 + nl + extra + comment;
  }
  if (o !== end) fail("Diretório ZIP incoerente.");
  ranges.sort((a,b) => a[0] - b[0]);
  for (let i = 1; i < ranges.length; i++) { const a = ranges[i-1], b = ranges[i]; if (a && b && a[1] > b[0]) fail("Entradas ZIP sobrepostas."); }
  return { entries, expanded };
}

const crcTable = Uint32Array.from({ length: 256 }, (_, n) => { for (let k=0;k<8;k++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1; return n >>> 0; });
/** Sequential 4 KiB input/CRC chunks, yielding only when the 12 ms budget expires. */
export async function readZip(bytes: Uint8Array, entries: ZipEntry[], progress?: (done: number, total: number) => void, signal?:AbortSignal): Promise<Record<string, Uint8Array>> {
  const files: Record<string, Uint8Array> = Object.create(null);
  let real = 0, done = 0;
  const checkpoint = createImportBudget(signal);
  for (const entry of entries) {
    signal?.throwIfAborted();
    const chunks: Uint8Array[] = []; let size = 0, crc = 0xffffffff, finished = false, crcChunks = 0;
    const receive = (chunk: Uint8Array, final: boolean) => {
      size += chunk.length; real += chunk.length;
      if (size > entry.size || real > LIMITS.maxExpandedBytes) fail("ZIP bomb: conteúdo real excede tamanho declarado ou 512 MiB.");
      chunks.push(chunk); finished = final;
    };
    const inflate = entry.method === 8 ? new Inflate(receive) : null;
    // Empty entries still need a final callback (DEFLATE normally has input).
    if (entry.compressed === 0 && !inflate) receive(new Uint8Array(), true);
    for (let offset = 0; offset < entry.compressed; offset += 4096) {
      signal?.throwIfAborted();
      const end = Math.min(entry.compressed, offset + 4096);
      const chunk = bytes.subarray(entry.start + offset, entry.start + end);
      if (inflate) inflate.push(chunk, end === entry.compressed);
      else receive(chunk, end === entry.compressed);
      // A small compressed input can expand to a large output: CRC must be budgeted too.
      while (crcChunks < chunks.length) {
        const output = chunks[crcChunks++]; if (!output) continue;
        for (let offset = 0; offset < output.length; offset += 4096) {
          const stop = Math.min(offset + 4096, output.length);
          for (let i = offset; i < stop; i++) crc = (crcTable[(crc ^ (output[i] ?? 0)) & 255] ?? 0) ^ (crc >>> 8);
          const pause = checkpoint(); if (pause) await pause;
        }
      }
      const pause = checkpoint(); if (pause) await pause;
    }
    if (!finished || size !== entry.size || ((crc ^ 0xffffffff) >>> 0) !== entry.crc) fail("ZIP corrompido: tamanho real ou CRC não confere.");
    if (!entry.name.endsWith("/")) {
      const data = new Uint8Array(size); let o = 0;
      for (const c of chunks) {
        for (let offset = 0; offset < c.length; offset += 4096) {
          data.set(c.subarray(offset, offset + 4096), o + offset);
          const pause = checkpoint(); if (pause) await pause;
        }
        o += c.length;
      }
      files[entry.name] = data;
    }
    progress?.(++done, entries.length);
    const pause = checkpoint(); if (pause) await pause;
  }
  return files;
}
