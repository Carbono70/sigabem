import { createFileRoute, Link } from "@tanstack/react-router";
import { FolderOpen, Upload } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Back, FlowTitle } from "@/components/flow-ui";
import { pageHead } from "@/lib/page-head";
import { HOMOLOGATION_MESSAGE } from "@/lib/homologation";

export const Route = createFileRoute("/repositorio/publicar")({
  head: () => pageHead("Publicar mapa", "Publicação remota desativada na homologação local do SigaBem."),
  component: PublishPage,
});

export function PublishPage() {
  return <div className="space-y-5">
    <Back to="/mapa" />
    <FlowTitle>Publicar mapa</FlowTitle>
    <section className="support-band space-y-3" aria-labelledby="publish-unavailable">
      <Upload aria-hidden className="size-6" />
      <h2 id="publish-unavailable" className="text-xl font-bold">Publicação remota desativada</h2>
      <p role="status" className="font-semibold">{HOMOLOGATION_MESSAGE}</p>
      <p className="text-sm">Nenhum arquivo, conta ou catálogo é acessado. Você pode validar e usar um mapa localmente.</p>
      <Button asChild variant="outline" className="w-full"><Link to="/mapas/carregar"><FolderOpen aria-hidden />Carregar arquivo local</Link></Button>
    </section>
  </div>;
}

