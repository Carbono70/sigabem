import { Accessibility, Footprints } from "lucide-react";
import { IconBadge } from "./flow-ui";

function TactileTile({ directional = false }: { directional?: boolean }) {
  return <svg viewBox="0 0 32 32" fill="none" stroke="currentColor" strokeWidth="2" className="size-6" aria-hidden="true"><rect x="3" y="3" width="26" height="26" rx="2" />{directional ? [9, 16, 23].map(x => <path key={x} d={`M${x} 8v16`} strokeWidth="3" strokeLinecap="round" />) : [10, 16, 22].flatMap(y => [10, 16, 22].map(x => <circle key={`${x}-${y}`} cx={x} cy={y} r="1.5" fill="currentColor" stroke="none" />))}</svg>;
}
function PersonWithCane() {
  return <svg viewBox="0 0 32 32" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="size-6" aria-hidden="true"><circle cx="14" cy="5" r="3" /><path d="m13 11-3 8 6 3 2 8M13 11l6 6h5M12 20l-4 10M24 30V17c0-3 4-3 4 0" /></svg>;
}
export function ServiceIcons({ mobility = false }: { mobility?: boolean }) {
  return <span aria-hidden="true" className="service-icons">{mobility ? <><IconBadge tone="coral"><Accessibility /></IconBadge><IconBadge tone="amber"><PersonWithCane /></IconBadge></> : <><IconBadge tone="amber"><Footprints /></IconBadge><IconBadge tone="coral"><TactileTile /></IconBadge></>}</span>;
}
