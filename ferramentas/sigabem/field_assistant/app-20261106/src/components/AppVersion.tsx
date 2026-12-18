import { useState } from "react";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { RUNNING_BUILD, builtAtLabel } from "@/lib/build-info";
import { cn } from "@/lib/utils";

export function AppVersion({ className }: { className?: string }) {
  const [copied, setCopied] = useState("");
  const b = RUNNING_BUILD;
  const text = `Versão ${b.id} · gerada ${b.built_at ?? "indisponível"} · git ${b.git_sha ?? "indisponível"} · ${b.source}`;
  return (
    <Dialog>
      <DialogTrigger className={cn("text-xs underline underline-offset-2 opacity-80", className)}>Versão do aplicativo</DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Versão do aplicativo</DialogTitle>
          <DialogDescription>Esta é a versão que está rodando neste aparelho agora, gravada quando o aplicativo foi gerado.</DialogDescription>
        </DialogHeader>
        <dl className="grid gap-2 text-sm">
          <div><dt className="font-semibold">Identificador</dt><dd className="break-all font-mono" data-testid="build-id">{b.id}</dd></div>
          <div><dt className="font-semibold">Gerada em</dt><dd>{builtAtLabel(b.built_at)}</dd></div>
          <div><dt className="font-semibold">Revisão do código</dt><dd className="font-mono">{b.git_sha ?? "Não disponível nesta geração"}</dd></div>
          <div><dt className="font-semibold">Origem</dt><dd>{b.source === "build" ? "Versão gerada para uso" : b.source === "dev" ? "Prévia de desenvolvimento" : "Identificador indisponível"}</dd></div>
        </dl>
        <p className="text-sm text-muted-foreground">
          A revisão indica o código usado ao gerar esta versão, não alterações posteriores. Uma versão nova só chega ao aparelho depois de publicada; abra o aplicativo com internet e recarregue para recebê-la.
        </p>
        <Button variant="outline" onClick={() => navigator.clipboard?.writeText(text).then(() => setCopied("Copiado"), () => setCopied("Não foi possível copiar; selecione o texto acima"))}>Copiar versão</Button>
        {copied && <p role="status" className="text-sm">{copied}</p>}
      </DialogContent>
    </Dialog>
  );
}

