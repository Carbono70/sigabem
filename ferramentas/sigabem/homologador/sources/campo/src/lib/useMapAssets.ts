import { useEffect, useState } from "react";
import { getMap, type MapAssets } from "./db";

export function useMapAssets(projectId: string | null, packagesKey: number) {
  const [a, setA] = useState<MapAssets | null>(null);
  useEffect(() => {
    if (!projectId) return setA(null);
    let live = true;
    void getMap(projectId).then((m) => live && setA(m ?? null));
    return () => {
      live = false;
    };
  }, [projectId, packagesKey]);
  return a;
}
