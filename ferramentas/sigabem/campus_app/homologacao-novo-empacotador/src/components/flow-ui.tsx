import { useEffect, useRef } from "react";

export function IconBadge({ children, tone = "blue" }: { children: React.ReactNode; tone?: "blue" | "lilac" | "amber" | "coral" }) {
  return <span aria-hidden="true" className={`icon-badge icon-badge-${tone}`}>{children}</span>;
}

export function FlowTitle({ children, focusKey }: { children: React.ReactNode; focusKey?: string }) {
  const ref = useRef<HTMLHeadingElement>(null);
  useEffect(() => { ref.current?.focus(); }, [focusKey]);
  return <h1 ref={ref} tabIndex={-1} className="text-2xl font-bold">{children}</h1>;
}
/** Navigation is now centralized in the shared top menu. Kept for existing page imports. */
export function Back(_props: { to?: "/" | "/orientacao" | "/mapa" }) { return null; }
export function PointLabel({ destination = false, children }: { destination?: boolean; children: React.ReactNode }) {
  return <span className="inline-flex items-center gap-2 font-semibold"><span aria-hidden className={destination ? "point-marker point-destination" : "point-marker point-origin"} />{children}</span>;
}
