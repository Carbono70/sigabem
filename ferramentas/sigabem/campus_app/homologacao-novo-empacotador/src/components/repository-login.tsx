import { FolderOpen } from "lucide-react";
import { Link } from "@tanstack/react-router";
import { Button } from "./ui/button";
import { HOMOLOGATION_MESSAGE } from "@/lib/homologation";

export function RepositoryLogin() {
  return <div className="space-y-3">
    <p role="status" className="font-semibold">{HOMOLOGATION_MESSAGE}</p>
    <p className="text-sm">Entrar, criar cadastro e baixar mapas estão desativados nesta cópia.</p>
    <Button asChild variant="outline" className="w-full"><Link to="/mapas/carregar"><FolderOpen aria-hidden />Carregar arquivo local</Link></Button>
  </div>;
}

