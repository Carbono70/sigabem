export function BlocksIcon({ className = "size-7" }: { className?: string }) {
  return <svg viewBox="0 0 34 34" fill="none" stroke="currentColor" strokeWidth="1.7" className={className} aria-hidden="true"><path d="M3 20 14 7l15 6-11 14zM3 20v3l15 7 11-14v-3M18 27v3"/>{[[13,12],[18,14],[23,16],[10,16],[15,18],[20,20],[7,20],[12,22],[17,24]].map(([x,y],i)=><ellipse key={i} cx={x} cy={y} rx="1.2" ry=".7" fill="currentColor"/>)}</svg>;
}
export function PathIcon({ className = "size-7" }: { className?: string }) {
  return <svg viewBox="0 0 34 34" fill="none" stroke="currentColor" strokeWidth="1.7" className={className} aria-hidden="true"><path d="M3 22 14 7l15 6-11 16zM3 22v3l15 7 11-16v-3M10 20l9-10M14 22l9-10M18 24l9-10"/></svg>;
}
