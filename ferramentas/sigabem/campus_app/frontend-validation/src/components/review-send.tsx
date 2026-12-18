import { Download, Share2, X } from "lucide-react";
import { Button } from "./ui/button";
import { buildReviewExport, type ExportInput } from "@/lib/review/export";
export interface PreparedReview { file: File; url: string }
export async function prepareReviewFile(input: ExportInput): Promise<PreparedReview> {
  const result = await buildReviewExport(input);
  if (!result.ok) throw new Error(result.errors.join(" "));
  const file = new File([result.bytes as unknown as ArrayBuffer], result.fileName, { type: "application/zip" });
  return { file, url: URL.createObjectURL(file) };
}
export function SenderField({ name, setName, disabled }: { name: string; setName: (n: string) => void; disabled?: boolean }) {
  return <div className="space-y-1"><label htmlFor="review-sender" className="font-semibold">Seu nome para identificar o envio</label><input id="review-sender" value={name} maxLength={80} disabled={disabled} onChange={e => setName(e.target.value)} className="w-full border-2 rounded-md p-2 bg-card" aria-describedby="sender-hint" /><p id="sender-hint" className="text-sm">Confira ou edite: esse nome ficará no arquivo como remetente, sem comprovar autoria dos relatos.</p></div>;
}
export function ReviewSendPanel({ prepared, cancel, message }: { prepared: PreparedReview; cancel: () => void; message: (m: string) => void }) {
  const canShare = typeof navigator !== "undefined" && typeof navigator.canShare === "function" && navigator.canShare({ files: [prepared.file] });
  const share = () => {
    // Direct click: no await before invoking the native sheet (user activation).
    navigator.share({ files: [prepared.file], title: "Anotações de campo — SigaBem" }).then(() => message("Arquivo entregue ao compartilhamento do aparelho; o recebimento não foi confirmado.")).catch((e: unknown) => message(e instanceof DOMException && e.name === "AbortError" ? "Compartilhamento cancelado. A anotação continua salva." : "Não foi possível compartilhar. Baixe o arquivo e envie manualmente."));
  };
  return <section className="space-y-2 border-t-2 pt-3" aria-label="Arquivo pronto"><h2 tabIndex={-1} id="review-file-ready" className="font-semibold">Arquivo pronto</h2><p className="text-sm">{prepared.file.name}</p><div className="control-grid"><Button type="button" disabled={!canShare} onClick={share}><Share2 aria-hidden />Compartilhar</Button><Button asChild variant="outline"><a href={prepared.url} download={prepared.file.name}><Download aria-hidden />Baixar arquivo</a></Button><Button type="button" variant="ghost" onClick={cancel}><X aria-hidden />Cancelar</Button></div>{!canShare && <p className="text-sm">Este navegador não compartilha arquivos. Use o download.</p>}<p className="text-sm">Nada é enviado automaticamente. Cancelar mantém a anotação.</p></section>;
}