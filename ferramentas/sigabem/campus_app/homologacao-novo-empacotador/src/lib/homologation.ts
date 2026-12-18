export const HOMOLOGATION_TITLE = "SigaBem — Homologação";
export const HOMOLOGATION_MESSAGE = "Indisponível na homologação; use arquivos locais.";
export const HOMOLOGATION_BANNER = "HOMOLOGAÇÃO — dados somente neste aparelho";

/**
 * Meta CSP is the first non-encoding metadata entry rendered by __root.tsx.
 * Same-origin assets and the PWA keep working; local blob audio/images remain allowed.
 */
export const HOMOLOGATION_CSP = [
  "default-src 'self'",
  "connect-src 'self'",
  "img-src 'self' blob: data:",
  "media-src 'self' blob:",
  "font-src 'self'",
  "style-src 'self' 'unsafe-inline'",
  "script-src 'self' 'unsafe-inline'",
  "worker-src 'self' blob:",
  "manifest-src 'self'",
  "object-src 'none'",
  "form-action 'self'",
  "base-uri 'self'",
].join("; ");

export class HomologationNetworkError extends Error {
  constructor() {
    super(HOMOLOGATION_MESSAGE);
    this.name = "HomologationNetworkError";
  }
}

