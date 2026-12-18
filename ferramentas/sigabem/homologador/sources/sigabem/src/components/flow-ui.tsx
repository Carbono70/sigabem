import { useEffect, useRef } from "react";
import { Link } from "@tanstack/react-router";
import { ArrowLeft } from "lucide-react";
import { Button } from "./ui/button";

export function IconBadge({ children, tone = "blue" }: { children: React.ReactNode; tone?: "blue" | "lilac" | "amber" | "coral" }) {
  return <span aria-hidden="true" className={`icon-badge icon-badge-${tone}`}>{children}</span>;
}

export function FlowTitle({ children, focusKey }: { children: React.ReactNode; focusKey?: string }) {
  const ref = useRef<HTMLHeadingElement>(null);
  useEffect(() => { ref.current?.focus(); }, [focusKey]);
  return <h1 ref={ref} tabIndex={-1} className="text-2xl font-bold">{children}</h1>;
}
export function Back({ to = "/" }: { to?: "/" | "/orientacao" | "/mapa" }) {
  return <Button asChild variant="ghost" size="sm" className="justify-start px-0"><Link to={to}><ArrowLeft aria-hidden />Voltar</Link></Button>;
}
export function PointLabel({ destination = false, children }: { destination?: boolean; children: React.ReactNode }) {
  return <span className="inline-flex items-center gap-2 font-semibold"><span aria-hidden className={destination ? "point-marker point-destination" : "point-marker point-origin"} />{children}</span>;
}
