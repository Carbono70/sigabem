import { useEffect, useState } from "react";
import { supabase } from "@/integrations/homologation/client";
import { displayName, loadSender, metadataDisplayName, saveSender } from "./sender";
export function useSender(owner: string | null) {
  const [state, setState] = useState<{ owner: string | null; name: string }>({ owner: null, name: "" });
  useEffect(() => {
    let live = true;
    setState({ owner, name: owner ? loadSender(owner) : "" });
    if (owner && !loadSender(owner)) void supabase.auth.getSession().then(({ data }) => {
      if (!live || data.session?.user.id !== owner) return;
      const name = metadataDisplayName(data.session.user.user_metadata);
      setState(s => s.owner === owner && !s.name ? { owner, name } : s);
    }).catch(() => {});
    return () => { live = false; };
  }, [owner]);
  return { name: state.owner === owner ? state.name : "", setName: (name: string) => setState({ owner, name }), remember: () => owner && state.owner === owner ? saveSender(owner, displayName(state.name)) : false };
}
