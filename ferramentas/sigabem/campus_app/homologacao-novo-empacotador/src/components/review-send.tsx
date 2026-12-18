import { Download, X } from "lucide-react";
import { Button } from "./ui/button";
import { buildReviewExport, type ExportInput } from "@/lib/review/export";
import { HOMOLOGATION_MESSAGE } from "@/lib/homologation";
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
export function ReviewSendPanel({ prepared, cancel }: { prepared: PreparedReview; cancel: () => void; message: (m: string) => void }) {
  return <section className="space-y-2 border-t-2 pt-3" aria-label="Arquivo pronto">
    <h2 tabIndex={-1} id="review-file-ready" className="font-semibold">Arquivo pronto</h2>
    <p className="text-sm">{prepared.file.name}</p>
    <p role="status" className="font-semibold">Envio remoto: {HOMOLOGATION_MESSAGE}</p>
    <div className="control-grid"><Button asChild variant="outline"><a href={prepared.url} download={prepared.file.name}><Download aria-hidden />Baixar arquivo</a></Button><Button type="button" variant="ghost" onClick={cancel}><X aria-hidden />Cancelar</Button></div>
    <p className="text-sm">O compartilhamento também está desativado. Baixe o arquivo para mantê-lo local; cancelar mantém a anotação.</p>
  </section>;
}

