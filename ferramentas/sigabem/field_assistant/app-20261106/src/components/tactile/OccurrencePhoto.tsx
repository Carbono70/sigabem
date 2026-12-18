import { useEffect, useRef, useState } from "react";
import { Camera, Check } from "lucide-react";
import { Button } from "../ui/button";
import { OccurrencePhotoSelection, type PhotoResult } from "@/lib/tactile/occurrence-photo";
export function OccurrencePhoto({ index, ids, urls, disabled, capturePending = false, onSelect, onPreview, onCapture, onFile, onClose = () => {} }: {
  index: number; ids: string[]; urls: Record<string,string>; disabled: boolean;
  capturePending?: boolean;
  onSelect: (ids:string[])=>void; onPreview: (video:HTMLVideoElement)=>Promise<void>;
  onCapture: (isCurrent:()=>boolean)=>Promise<PhotoResult>; onFile: (f:File, isCurrent:()=>boolean)=>Promise<PhotoResult>;
  onClose?: ()=>void;
}) {
  const [open,setOpen] = useState(false), [message,setMessage] = useState("");
  const [pending,setPending] = useState(false);
  const [opening,setOpening] = useState(false);
  const previewPending = useRef(false);
  const video = useRef<HTMLVideoElement>(null);
  const selection = useRef(new OccurrencePhotoSelection());
  const mounted = useRef(true);
  const close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    selection.current.activate();
    mounted.current = true;
    return () => { mounted.current = false; selection.current.dispose(); close.current(); };
  }, []);
  function cancel() { selection.current.invalidate(); setOpen(false); close.current(); }
  async function take(file?: File) {
    if (disabled || capturePending || previewPending.current) return;
    const current = selection.current.begin();
    if (!current) return;
    setPending(true); setMessage("Foto em processamento; você pode continuar sem foto.");
    try {
      const result = await (file ? onFile(file, current) : onCapture(current));
      if (current()) {
        setOpen(false);
        setMessage(result === "selected" ? "Nova foto selecionada; original anterior preservado." : "Nenhuma nova foto selecionada.");
      }
    } catch (e) {
      if (current()) setMessage(`${String(e)} Anexe um original ou continue sem foto.`);
    } finally {
      selection.current.finish();
      close.current();
      // Unmount invalidates ownership; no state update after leaving the panel.
      if (mounted.current) setPending(false);
    }
  }
  async function preview() {
    if (previewPending.current || pending || capturePending || !video.current) return;
    previewPending.current=true; setOpening(true);
    const current=selection.current.current();
    try { await onPreview(video.current); if (!current()) close.current(); }
    catch(e) { if(current())setMessage(String(e)); }
    finally { previewPending.current=false; if(mounted.current)setOpening(false); }
  }
  return <div className="space-y-2">
    {ids.map(id=>urls[id] && <img key={id} src={urls[id]} alt={`Foto da ocorrência ${index+1}`} className="max-h-48 max-w-full rounded-md object-contain" />)}
    <p className="text-sm">{ids.length ? "Foto vinculada; confira a seleção." : "Sem foto. Se desejar, vá ao local e fotografe a ocorrência. A foto é opcional."}</p>
    {ids.length>0 && <Button variant="outline" size="tap" disabled={disabled} onClick={()=>{cancel();onSelect(ids);setMessage("Foto selecionada para esta ocorrência.");}}><Check />Usar esta foto</Button>}
    <Button variant="outline" size="tap" disabled={disabled || pending || capturePending} onClick={()=>{selection.current.invalidate();setOpen(true);setMessage("");}}><Camera />{ids.length ? "Tirar outra" : "Fotografar ocorrência agora"}</Button>
    {open && <div className="space-y-2">
      <video ref={video} autoPlay muted playsInline aria-label={`Câmera da ocorrência ${index+1}`} className="w-full max-h-64 bg-muted object-contain" />
      <Button variant="outline" size="tap" disabled={disabled || pending || capturePending || opening} onClick={()=>void preview()}><Camera />Ativar câmera da ocorrência</Button>
      <Button variant="destructive" size="tap" disabled={disabled || pending || capturePending || opening} onClick={()=>void take()}>Fotografar ocorrência {index+1}</Button>
      {opening && <p role="status">Aguardando ativação da câmera.</p>}
      <Button variant="ghost" size="tap" onClick={()=>{cancel();setMessage("Câmera fechada; captura pendente não selecionará uma foto.");}}>Fechar câmera</Button>
    </div>}
    <label className="block text-sm">Anexar original à ocorrência {index+1}<input type="file" accept="image/jpeg,image/png,image/webp" aria-label={`Foto da ocorrência ${index+1}`} disabled={disabled || pending || capturePending} onChange={v=>{const f=v.target.files?.[0];if(f)void take(f);v.target.value="";}} /></label>
    <Button variant="ghost" size="tap" disabled={disabled} onClick={()=>{cancel();onSelect([]);setMessage("Sem foto selecionada; os arquivos anteriores permanecem guardados.");}}>Continuar sem foto</Button>
    {(pending || capturePending) && <p role="status" className="text-sm">Foto em processamento. Novo disparo indisponível; continuar sem foto permanece disponível.</p>}
    <p className="text-xs text-muted-foreground">A ausência de foto desta ocorrência não impede enviar.</p>
    {message && <p role="status" className="text-sm">{message}</p>}
  </div>;
}
