export const DISTRIBUTION_BUCKET = "map-distributions-private";
export const DISTRIBUTION_SOURCE = "sigabem-private-distribution-v1";
export const DISTRIBUTION_ORIGINS = ["http://localhost:5173", "http://localhost:8080", "http://127.0.0.1:4173", "https://id-preview--d007bb20-22fd-4c22-87d2-84cbacac45c9.lovable.app"];
export const releaseId = (id: string, sequence: number) => `${id}:${sequence}`;
export function validatorAllows(user: { id: string; email?: string; email_confirmed_at?: string | null }, rows: { user_id: string | null; email: string | null; active: boolean }[]) {
  return rows.some(v => v.active && (v.user_id === user.id || (!!user.email_confirmed_at && v.email !== null && v.email === user.email?.toLowerCase())));
}
