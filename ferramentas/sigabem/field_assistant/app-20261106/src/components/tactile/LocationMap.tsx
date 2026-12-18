import { lazy, Suspense, useEffect, useState } from "react";
import { ClientOnly } from "@tanstack/react-router";
import { LocateFixed, Type, Focus } from "lucide-react";
import { Button } from "../ui/button";
import { get, type Snapshot } from "@/lib/tactile/db";
import type { Sample } from "@/lib/tactile/sensors";
import { VectorBoundary } from "./VectorBoundary";
import { packageHasNames } from "@/lib/tactile/map-presentation";
const Vector = lazy(() => import("./VectorViewport"));
export function LocationMap({
  snapshot,
  segmentId,
  gps,
  gpsEnabled,
  onGPS,
}: {
  snapshot: Snapshot;
  segmentId: string;
  gps: Sample | null;
  gpsEnabled: boolean;
  onGPS: () => void;
}) {
  const [geojson, setGeojson] = useState<unknown>(null),
    [fallback, setFallback] = useState(""),
    [labels, setLabels] = useState(false),
    [reframe, setReframe] = useState(0),
    [error, setError] = useState("");
  useEffect(() => {
    let url = "";
    void get<{ files: Record<string, Uint8Array> }>("packages", snapshot.manifest.package_id)
      .then((p) => {
        if (!p) {
          setError("Mapa indisponível");
          return;
        }
        try {
          setGeojson(JSON.parse(new TextDecoder().decode(p.files["map.geojson"])));
        } catch {
          setError("Vetor indisponível");
        }
        const file =
          snapshot.mission.locator?.detail_file ??
          snapshot.mission.segment_guides?.[segmentId]?.detail.file;
        if (file && p.files[file]) {
          url = URL.createObjectURL(new Blob([p.files[file] as BlobPart], { type: "image/png" }));
          setFallback(url);
        }
      })
      .catch(() => setError("Mapa indisponível"));
    return () => {
      if (url) URL.revokeObjectURL(url);
    };
  }, [snapshot, segmentId]);
  return (
    <div className="space-y-2">
      <div className="flex gap-2 flex-wrap">
        <Button
          variant={gpsEnabled ? "chosen" : "outline"}
          size="tap"
          onClick={onGPS}
          aria-pressed={gpsEnabled}
        >
          <LocateFixed />
          GPS
        </Button>
        <Button
          variant="outline"
          size="tap"
          onClick={() => setLabels(!labels)}
          aria-pressed={labels}
        >
          <Type />
          Textos {labels ? "ligados" : "desligados"}
        </Button>
        <Button
          variant="ghost"
          size="tap"
          title="Centralizar segmento"
          aria-label="Centralizar segmento"
          onClick={() => setReframe((n) => n + 1)}
        >
          <Focus />
          Centralizar
        </Button>
      </div>
      {labels && geojson && !packageHasNames(geojson) ? <p role="status" className="text-sm text-muted-foreground">Este pacote não contém nomes nas geometrias do mapa.</p> : null}
      <div className="tactile-map overflow-hidden rounded-lg border border-border">
        {error ? (
          fallback ? (
            <img
              src={fallback}
              alt="Imagem offline alternativa do segmento"
              className="h-full w-full object-contain"
            />
          ) : (
            <p role="status">{error}</p>
          )
        ) : geojson ? (
          <VectorBoundary fallback={fallback ? <img src={fallback} alt="Imagem offline alternativa do segmento" className="h-full w-full object-contain" /> : <p>Vetor indisponível; confirme o local manualmente.</p>}><ClientOnly>
            <Suspense fallback={<p>Carregando mapa…</p>}>
              <Vector
                geojson={geojson}
                mission={snapshot.mission}
                segmentId={segmentId}
                gps={gps}
                labels={labels}
                reframe={reframe}
              />
            </Suspense>
          </ClientOnly></VectorBoundary>
        ) : (
          <p>Carregando mapa…</p>
        )}
      </div>
    </div>
  );
}

