import { useState } from "react";
import { Trash2 } from "lucide-react";
import { Button } from "../ui/button";
import { AlertDialog, AlertDialogContent, AlertDialogTitle, AlertDialogDescription, AlertDialogFooter, AlertDialogCancel } from "../ui/alert-dialog";
import type { Work } from "@/lib/tactile/db";
import { executionDate, executionState, newestExecutions } from "@/lib/tactile/execution-presentation";

export function ExecutionList({ works, segment, disabled, onOpen, onDelete }: {
  works: Work[]; segment: number | string; disabled: boolean;
  onOpen: (id: string) => void; onDelete: (id: string) => Promise<void>;
}) {
  const [target, setTarget] = useState<Work | null>(null), [deleting, setDeleting] = useState(false), [error, setError] = useState("");
  async function remove() {
    if (!target || deleting) return;
    setDeleting(true); setError("");
    try { await onDelete(target.id); setTarget(null); }
    catch (err) { setError(err instanceof Error ? err.message : String(err)); }
    finally { setDeleting(false); }
  }
  return <>
    <ul className="space-y-2 mt-2">
      {newestExecutions(works).map(w => <li key={w.id} className="flex gap-2 items-center">
        <Button variant="outline" size="tap" className="flex-1 min-w-0 h-auto whitespace-normal justify-start text-left" disabled={disabled} onClick={() => onOpen(w.id)}>
          <span><span className="block font-semibold">{executionDate(w.execution.captured_at)}</span><span className="block text-xs">Segmento {segment} · {executionState(w.state)}</span></span>
        </Button>
        <Button variant="ghost" size="tap" disabled={disabled} aria-label={`Apagar vistoria do segmento ${segment}, ${executionDate(w.execution.captured_at)}`} title="Apagar vistoria deste aparelho" onClick={() => { setError(""); setTarget(w); }}><Trash2 /></Button>
      </li>)}
    </ul>
    <AlertDialog open={!!target} onOpenChange={open => { if (!open && !deleting) setTarget(null); }}>
      <AlertDialogContent>
        <AlertDialogTitle>Apagar vistoria do segmento {segment}?</AlertDialogTitle>
        <AlertDialogDescription>{target && executionDate(target.execution.captured_at)}. Apagará desta aplicação e deste aparelho a vistoria, fotos, vídeos e ZIP local. Arquivos já baixados, mapas e outras vistorias não serão apagados. Esta ação não pode ser desfeita.</AlertDialogDescription>
        {error && <p role="alert" className="text-sm text-destructive">Não foi possível apagar: {error}</p>}
        <AlertDialogFooter><AlertDialogCancel disabled={deleting}>Cancelar</AlertDialogCancel><Button variant="destructive" size="tap" disabled={deleting} onClick={() => void remove()}>{deleting ? "Apagando…" : "Apagar deste aparelho"}</Button></AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  </>;
}
