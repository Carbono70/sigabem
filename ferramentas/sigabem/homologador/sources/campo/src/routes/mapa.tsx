import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { LazyMap } from "@/components/LazyMap";
import { EmptyImport } from "@/components/AppShell";
import { useApp, useCurrentMission } from "@/lib/store";
import { useMapAssets } from "@/lib/useMapAssets";
import { useGps } from "@/lib/sensors";

export const Route = createFileRoute("/mapa")({
  head: () => ({
    meta: [
      { title: "Mapa offline — Gragoatá Campo" },
      { name: "description", content: "Mapa offline com os segmentos e alvos de foto da missão." },
      { property: "og:title", content: "Mapa offline — Gragoatá Campo" },
      { property: "og:description", content: "Mapa offline com os segmentos e alvos de foto da missão." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: MapPage,
});

function MapPage() {
  const app = useApp();
  const mission = useCurrentMission() ?? app.missions[0] ?? null;
  const assets = useMapAssets(app.projectId, app.packages.length);
  const gps = useGps(!!mission);
  const nav = useNavigate();
  if (app.loaded && !mission) return <EmptyImport />;
  return (
    <div className="relative h-[calc(100dvh-8.5rem)]">
      <LazyMap
        assets={assets}
        mission={mission}
        photographer={gps.fix ? { lon: gps.fix.lon, lat: gps.fix.lat, accuracy: gps.fix.accuracy } : null}
        photoPoints={app.photos.filter((p) => p.mission_id === mission?.id).map((p) => ({ lon: p.longitude, lat: p.latitude, dir: p.direction_deg }))}
        onSegmentClick={(id) => {
          if (mission) app.setMissionId(mission.id);
          void nav({ to: "/coleta", search: { seg: id } });
        }}
      />
      <div className="pointer-events-none absolute inset-x-3 top-3 rounded-lg bg-card/95 p-2.5 text-sm shadow-card">
        <p className="font-semibold">{mission?.title}</p>
        <p className="text-xs text-muted-foreground">
          {gps.fix ? `GPS ±${Math.round(gps.fix.accuracy ?? 0)} m` : gps.error ?? "Aguardando GPS…"} · Toque num segmento para validar
        </p>
      </div>
    </div>
  );
}
