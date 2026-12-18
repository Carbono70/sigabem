import { Download, ShieldAlert } from "lucide-react";
import { Button } from "../ui/button";
import type { MediaDiagnostic } from "@/lib/tactile/integrity";
export function IntegrityPanel({ items, busy, onDownload, onReport, onReplacement }: { items: MediaDiagnostic[]; busy: boolean; onDownload: (id:string)=>void; onReport: ()=>void; onReplacement: ()=>void }) {
  return <section className="space-y-3 border-t border-border pt-3" aria-label="Diagnóstico dos originais locais">
    <h3 className="font-bold flex items-center gap-2"><ShieldAlert />Diagnóstico dos originais locais</h3>
    <p className="text-sm">Nada foi apagado ou corrigido automaticamente. Baixe os bytes disponíveis antes de limpar dados, trocar de aparelho ou reinstalar. Um arquivo incompleto ou divergente pode não abrir.</p>
    {items.map(item=><div key={item.id} className="border-t border-border pt-2 space-y-2">
      <p className="font-semibold">{item.label} · {item.status === "verified" ? "Verificada" : item.status === "missing_hash" ? "Hash ausente" : item.status === "divergent" ? "Hash divergente" : "Partes/registro inconsistentes"}</p>
      <p className="text-xs break-all">ID: {item.id}</p><p className="text-sm">{item.detail}</p>
      {item.recovery && <p className="text-sm font-semibold" data-recovery={item.recovery.status}>{item.recovery.status === "recovered" ? "Original recuperável — leitura alternativa verificada" : item.recovery.status === "not_recovered" ? "Leitura alternativa não confirmou o original" : "Leitura alternativa não aplicável"}: {item.recovery.detail}{item.recovery.part_bytes_read ? ` Bytes lidos por parte: ${item.recovery.part_bytes_read.join(", ")}.` : ""}</p>}
      <p className="text-xs">Bytes: {item.actualBytes ?? "?"} / {item.expectedBytes ?? "?"} · Partes: {item.actualChunks ?? "?"} / {item.expectedChunks ?? "?"}</p>
      <Button size="tap" variant="outline" disabled={busy} onClick={()=>onDownload(item.id)}><Download />{item.recovery?.status === "recovered" ? `Baixar ${item.label.toLowerCase()} recuperada (verificada)` : `Baixar ${item.label.toLowerCase()} local`}</Button>
    </div>)}
    <Button variant="outline" size="tap" disabled={busy} onClick={onReport}>Baixar diagnóstico</Button>
    <p className="text-sm">Sem referência confiável, não é possível comprovar a integridade original. Uma nova coleta mantém esta versão congelada e registra que a substitui; as fotos e vídeos antigos permanecem neste aparelho.</p>
    <Button variant="field" size="tap" disabled={busy} onClick={onReplacement}>Criar nova coleta vinculada</Button>
  </section>;
}
