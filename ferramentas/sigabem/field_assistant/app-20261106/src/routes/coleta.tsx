import { createFileRoute } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { EmptyImport } from "@/components/AppShell";
import { ValidatePanel } from "@/components/ValidatePanel";
import { PhotoPanel } from "@/components/PhotoPanel";
import { Button } from "@/components/ui/button";
import { useApp, useCurrentMission } from "@/lib/store";
import { useMapAssets } from "@/lib/useMapAssets";

export const Route = createFileRoute("/coleta")({
  validateSearch: (s: Record<string, unknown>): { seg?: string } => (typeof s["seg"] === "string" ? { seg: s["seg"] } : {}),
  head: () => ({
    meta: [
      { title: "Coleta — Gragoatá Campo" },
      { name: "description", content: "Validar segmentos e fotografar alvos nos quatro rumos, offline." },
      { property: "og:title", content: "Coleta — Gragoatá Campo" },
      { property: "og:description", content: "Validar segmentos e fotografar alvos, offline." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: CollectPage,
});

function CollectPage() {
  const app = useApp();
  const { seg } = Route.useSearch();
  const mission = useCurrentMission() ?? (app.missions.length === 1 ? app.missions[0]! : null);
  const assets = useMapAssets(app.projectId, app.packages.length);
  const canV = mission ? mission.mode !== "photos" : false;
  const canP = mission ? mission.mode !== "validate" : false;
  const [tab, setTab] = useState<"validate" | "photos">("validate");
  useEffect(() => {
    if (mission && !canV) setTab("photos");
    if (seg) setTab("validate");
  }, [mission, canV, seg]);

  if (!app.loaded) return null;
  if (!app.missions.length) return <EmptyImport />;
  if (!mission)
    return (
      <div className="mx-auto max-w-xl p-4">
        <h1 className="text-xl font-bold">Escolha uma missão</h1>
        <ul className="mt-3 space-y-2">
          {app.missions.map((m) => (
            <li key={m.id}><Button variant="choice" size="xl" className="w-full" onClick={() => app.setMissionId(m.id)}>{m.title}</Button></li>
          ))}
        </ul>
      </div>
    );

  return (
    <div className="mx-auto max-w-xl px-4 py-4">
      <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{mission.campaign_name}</p>
      <h1 className="text-xl font-bold">{mission.title}</h1>
      {canV && canP && (
        <div role="tablist" aria-label="Modo de coleta" className="mt-3 grid grid-cols-2 gap-2 rounded-xl bg-secondary p-1">
          {(["validate", "photos"] as const).map((t) => (
            <Button key={t} role="tab" aria-selected={tab === t} variant={tab === t ? "field" : "ghost"} size="tap" onClick={() => setTab(t)}>
              {t === "validate" ? "Validar segmentos" : "Fotografar"}
            </Button>
          ))}
        </div>
      )}
      <div className="mt-4">
        {tab === "validate" && canV ? <ValidatePanel key={mission.id} mission={mission} assets={assets} initialSeg={seg} /> : <PhotoPanel key={mission.id} mission={mission} assets={assets} />}
      </div>
    </div>
  );
}
