import { lazy, Suspense } from "react";
import { ClientOnly } from "@tanstack/react-router";
import type { FieldMapProps } from "./FieldMap";

const FieldMap = lazy(() => import("./FieldMap"));

export function LazyMap(props: FieldMapProps) {
  const fb = <div className="flex h-full w-full items-center justify-center bg-muted text-sm text-muted-foreground">Carregando mapa…</div>;
  return (
    <ClientOnly fallback={fb}>
      <Suspense fallback={fb}>
        <FieldMap {...props} />
      </Suspense>
    </ClientOnly>
  );
}
