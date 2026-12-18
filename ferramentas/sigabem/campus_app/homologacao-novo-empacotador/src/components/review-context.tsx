import { useId, useState } from "react";
import { FileText } from "lucide-react";
import { Button } from "./ui/button";
import type { ReviewContext } from "@/lib/review/model";

export function ReviewContextLine({ context, enlargedText = false }: { context: ReviewContext; enlargedText?: boolean }) {
  const [open, setOpen] = useState(false); const panel = useId();
  const route = context.origin_name && context.destination_name ? `${context.origin_name} - ${context.destination_name}` : context.route_title;
  const section = context.section?.ordinal ? `trecho ${context.section.ordinal}` : context.section?.title ?? context.instructions.map(i => i.id).join(" · ");
  const title = `Anotação: ${route}${section ? ` - ${section}` : ""}`;
  return <section className="space-y-2" aria-label="Contexto da anotação">
    <div className={`review-context-line${enlargedText ? " review-context-wrap" : ""}`}>
      <h1 aria-label={title}>
        <span className="review-context-prefix">Anotação:</span>
        <span className="review-context-names" title={route}>{route}</span>
        {section && <span className="review-context-suffix">- {section}</span>}
      </h1>
      <Button type="button" size="icon" variant="ghost" aria-label={open ? "Fechar roteiro" : "Abrir roteiro"} aria-expanded={open} aria-controls={panel} onClick={() => setOpen(v => !v)}><FileText aria-hidden /></Button>
    </div>
    <div id={panel} hidden={!open} className="space-y-2">
      <p>{title}</p>
      {context.section?.text ? <p>{context.section.text}</p> : <ul className="list-disc pl-6">{context.instructions.map(i => <li key={i.id}>{i.text}</li>)}</ul>}
      <p className="text-sm">{context.map_name ?? context.package_id} · versão {context.package_version} · {new Date(context.captured_at).toLocaleString("pt-BR")}</p>
    </div>
  </section>;
}
