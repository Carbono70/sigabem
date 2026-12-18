import { Link } from "@tanstack/react-router";
import { ArrowLeft, CircleHelp } from "lucide-react";
import { useApp } from "@/lib/app-state";
import { Button } from "./ui/button";
export function ReviewHeader() {
  const { session } = useApp();
  return <header className="brand-header review-header"><div className="brand-inner">
    <Button asChild variant="ghost" size="icon" className="review-header-action"><Link to={session && !session.arrived ? "/percurso" : "/anotacoes"} aria-label={session && !session.arrived ? "Voltar ao percurso" : "Voltar às anotações"}><ArrowLeft aria-hidden /></Link></Button>
    <img src="/brand/sigabem-horizontal-inversa.svg" className="review-small-logo" alt="SigaBem" width={110} height={38} />
    <Button asChild variant="ghost" size="icon" className="review-header-action"><Link to="/ajuda" aria-label="Ajuda"><CircleHelp aria-hidden /></Link></Button>
  </div></header>;
}
