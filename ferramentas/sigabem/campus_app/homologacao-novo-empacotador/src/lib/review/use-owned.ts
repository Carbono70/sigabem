import { useCallback, useEffect, useRef, useState } from "react";

/** Loads data for one owner; late responses for a previous owner are dropped and never rendered. */
export function useOwnedLoad<T>(owner: string | null, load: (owner: string) => Promise<T>) {
  const [state, setState] = useState<{ owner: string | null; data: T | null; error: boolean }>({ owner: null, data: null, error: false });
  const epoch = useRef(0); const ownerRef = useRef(owner); ownerRef.current = owner;
  const loadRef = useRef(load); loadRef.current = load;
  const reload = useCallback(async () => {
    const my = ++epoch.current; const who = ownerRef.current;
    setState({ owner: null, data: null, error: false });
    if (!who) return;
    try { const data = await loadRef.current(who); if (my === epoch.current && ownerRef.current === who) setState({ owner: who, data, error: false }); }
    catch { if (my === epoch.current && ownerRef.current === who) setState({ owner: who, data: null, error: true }); }
  }, []);
  useEffect(() => { void reload(); return () => { epoch.current++; }; }, [owner, reload]);
  const current = state.owner !== null && state.owner === owner;
  return { loaded: current, data: current ? state.data : null, error: current && state.error, reload, isCurrent: (who: string) => ownerRef.current === who };
}

