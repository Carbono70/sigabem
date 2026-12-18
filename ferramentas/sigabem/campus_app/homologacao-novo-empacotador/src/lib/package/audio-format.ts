/** Structural validation only, not a decoder or a guarantee of browser playback. */
export function isWav(b: Uint8Array): boolean {
  const s = (o: number) => String.fromCharCode(...b.subarray(o, o + 4));
  return b.length >= 12 && s(0) === "RIFF" && s(8) === "WAVE";
}

export function isMp3(b: Uint8Array): boolean {
  // Bound scans even when reopening a corrupted local blob.
  if (b.length < 8 || b.length > 256 * 1048576) return false;
  let o = 0;
  if (b[0] === 73 && b[1] === 68 && b[2] === 51) {
    const version = b[3], flags = b[5];
    if (b.length < 10 || version === undefined || flags === undefined || ![2, 3, 4].includes(version) || b[4] === 255) return false;
    if (flags & (version === 2 ? 0x3f : version === 3 ? 0x1f : 0x0f)) return false;
    let size = 0;
    for (let i = 6; i < 10; i++) { const v = b[i]; if (v === undefined || v > 127) return false; size = size * 128 + v; }
    o = 10 + size;
    if (version === 4 && (flags & 16)) {
      if (o + 10 > b.length || b[o] !== 51 || b[o + 1] !== 68 || b[o + 2] !== 73) return false;
      for (let i = 3; i < 10; i++) if (b[o + i] !== b[i]) return false;
      o += 10;
    }
    if (o >= b.length) return false;
  }
  let frames = 0, streamVersion = -1, streamRate = -1;
  while (o < b.length) {
    // Optional complete ID3v1 trailer, only after actual MPEG frames.
    if (frames >= 2 && b.length - o === 128 && b[o] === 84 && b[o + 1] === 65 && b[o + 2] === 71) return true;
    const h1 = b[o + 1], h2 = b[o + 2], h3 = b[o + 3];
    if (b[o] !== 255 || h1 === undefined || h2 === undefined || h3 === undefined || (h1 & 224) !== 224) return false;
    const version = (h1 >> 3) & 3, layer = (h1 >> 1) & 3, bitrateIndex = h2 >> 4, rateIndex = (h2 >> 2) & 3;
    if (version === 1 || layer !== 1 || bitrateIndex === 0 || bitrateIndex === 15 || rateIndex === 3 || (h3 & 3) === 2) return false;
    const rates = [44100, 48000, 32000];
    const rate = (rates[rateIndex] ?? 0) / (version === 3 ? 1 : version === 2 ? 2 : 4);
    const kbps = (version === 3 ? [0,32,40,48,56,64,80,96,112,128,160,192,224,256,320] : [0,8,16,24,32,40,48,56,64,80,96,112,128,144,160])[bitrateIndex] ?? 0;
    const size = Math.floor((version === 3 ? 144000 : 72000) * kbps / rate) + ((h2 >> 1) & 1);
    const sideInfo = version === 3 ? ((h3 >> 6) === 3 ? 17 : 32) : ((h3 >> 6) === 3 ? 9 : 17);
    if (size < 4 + ((h1 & 1) ? 0 : 2) + sideInfo || o + size > b.length) return false;
    if (frames && (streamVersion !== version || streamRate !== rate)) return false;
    streamVersion = version; streamRate = rate; frames++; o += size;
  }
  return frames >= 2;
}

export const audioMime = (path: string) => /\.mp3$/i.test(path) ? "audio/mpeg" : "audio/wav";
export const validAudioBytes = (path: string, bytes: Uint8Array) => /\.mp3$/i.test(path) ? isMp3(bytes) : isWav(bytes);
