/**
 * Inert homologation auth client. It has no URL, credential, storage, timer,
 * token refresh or network implementation. Local maps never depend on it.
 */
export interface InertAuthSession {
  access_token: string;
  user: { id: string; user_metadata?: Record<string, unknown> };
}
type AuthCallback = (event: string, session: InertAuthSession | null) => void;

const subscription = { unsubscribe: () => {} };

export const homologationClient = {
  auth: {
    getSession: async (): Promise<{ data: { session: InertAuthSession | null }; error: null }> => ({ data: { session: null }, error: null }),
    onAuthStateChange: (_callback: AuthCallback) => ({ data: { subscription } }),
    signOut: async () => ({ error: null }),
  },
};

// Keeps the existing provider call sites small while using this inert client.
export const supabase = homologationClient;

