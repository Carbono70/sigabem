import { Library } from "lucide-react";
import { IconBadge } from "@/components/flow-ui";
import { RepositoryLogin } from "./repository-login";

export function MapRepository() {
  return <section className="support-band space-y-3" aria-labelledby="repository-heading">
    <IconBadge tone="lilac"><Library aria-hidden className="size-6" /></IconBadge>
    <h2 id="repository-heading" className="text-xl font-bold">Repositório de mapas</h2>
    <RepositoryLogin />
    <p className="text-sm">Mapas importados continuam somente neste aparelho e podem ser usados sem internet.</p>
  </section>;
}

