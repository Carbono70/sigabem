import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import type { Observation } from "./contract";
import * as db from "./db";
import { setupPwa, checkOfflineReady, offlineDiagnosis, type OfflineState } from "./pwa";

type Data = {
  loaded: boolean;
  error: string | null;
  projectId: string | null;
  operator: { id: string; name: string } | null;
  missions: db.StoredMission[];
  observations: Observation[];
  photos: db.StoredPhoto[];
  reviews: Map<string, "accepted" | "rejected">;
  drafts: db.Draft[];
  packages: db.StoredPackage[];
  exports: db.ExportLog[];
};

type Ctx = Data & {
  refresh: () => Promise<void>;
  missionId: string | null;
  setMissionId: (id: string | null) => void;
  offline: OfflineState;
  recheckOffline: () => Promise<void>;
};

const empty: Data = {
  loaded: false,
  error: null,
  projectId: null,
  operator: null,
  missions: [],
  observations: [],
  photos: [],
  reviews: new Map(),
  drafts: [],
  packages: [],
  exports: [],
};

const AppCtx = createContext<Ctx | null>(null);

export function AppDataProvider({ children }: { children: ReactNode }) {
  const [data, setData] = useState<Data>(empty);
  const [missionId, setMissionIdState] = useState<string | null>(null);
  const [offline, setOffline] = useState<OfflineState>({ status: "installing" });

  const refresh = useCallback(async () => {
    try {
      const [projectId, operator, missions, observations, photos, reviews, drafts, packages, exports] = await Promise.all([
        db.getMeta<string>("project_id"),
        db.getMeta<{ id: string; name: string }>("operator"),
        db.listMissions(),
        db.listObservations(),
        db.listPhotos(),
        db.listReviews(),
        db.listDrafts(),
        db.listPackages(),
        db.listExports(),
      ]);
      missions.sort((a, b) => a.title.localeCompare(b.title, "pt-BR"));
      setData({
        loaded: true,
        error: null,
        projectId: projectId ?? null,
        operator: operator ?? null,
        missions,
        observations,
        photos,
        reviews: new Map(reviews.map((r) => [r.photo_id, r.status])),
        drafts,
        packages,
        exports,
      });
    } catch (e) {
      setData((d) => ({ ...d, loaded: true, error: e instanceof Error ? e.message : String(e) }));
    }
  }, []);

  useEffect(() => {
    void refresh();
    setMissionIdState(localStorage.getItem("gc.mission"));
    void setupPwa(setOffline);
  }, [refresh]);

  const setMissionId = useCallback((id: string | null) => {
    setMissionIdState(id);
    if (id) localStorage.setItem("gc.mission", id);
    else localStorage.removeItem("gc.mission");
  }, []);

  const recheckOffline = useCallback(async () => {
    if (offline.status === "disabled" || offline.status === "unsupported") return;
    if (await checkOfflineReady()) return setOffline({ status: "ready" });
    setOffline({ status: "error", message: await offlineDiagnosis() });
  }, [offline.status]);

  const value = useMemo(
    () => ({ ...data, refresh, missionId, setMissionId, offline, recheckOffline }),
    [data, refresh, missionId, setMissionId, offline, recheckOffline],
  );
  return <AppCtx.Provider value={value}>{children}</AppCtx.Provider>;
}

export function useApp(): Ctx {
  const c = useContext(AppCtx);
  if (!c) throw new Error("useApp fora do provider");
  return c;
}

export function useCurrentMission() {
  const app = useApp();
  const m = app.missions.find((x) => x.id === app.missionId) ?? null;
  return m;
}
