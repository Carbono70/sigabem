import { HOMOLOGATION_CSP } from "./homologation";

const existingPolicy = /<meta\b[^>]*http-equiv=(?:"Content-Security-Policy"|'Content-Security-Policy')[^>]*>\s*/gi;
const headWithOptionalCharset = /(<head[^>]*>\s*(?:<meta\b[^>]*charset=(?:"[^"]+"|'[^']+')[^>]*>\s*)?)/i;

/** Idempotently place the policy before every stylesheet, preload, script and other head tag. */
export function withEarliestHomologationCsp(html: string): string {
  const content = HOMOLOGATION_CSP.replaceAll("&", "&amp;").replaceAll('"', "&quot;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
  const meta = `<meta http-equiv="Content-Security-Policy" content="${content}">`;
  const cleaned = html.replace(existingPolicy, "");
  return cleaned.replace(headWithOptionalCharset, `$1${meta}`);
}

