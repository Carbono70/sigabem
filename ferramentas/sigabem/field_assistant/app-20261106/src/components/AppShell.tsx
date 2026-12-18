import { Link, useRouterState } from "@tanstack/react-router";
import { ClipboardList, Map as MapIcon, Camera, FolderArchive, WifiOff, CheckCircle2, Loader2, AlertTriangle } from "lucide-react";
import { useEffect, type ReactNode } from "react";
import { useApp } from "@/lib/store";
import { cn } from "@/lib/utils";
import { AppVersion } from "@/components/AppVersion";
import { installTopHistory, useScreenTop } from "@/lib/screen-top";

const TABS = [
  { to: "/", label: "Missões", icon: ClipboardList },
  { to: "/mapa", label: "Mapa", icon: MapIcon },
  { to: "/coleta", label: "Coleta", icon: Camera },
  { to: "/arquivos", label: "Arquivos", icon: FolderArchive },
] as const;

function OfflineChip() {
  const { offline } = useApp();
  const map = {
    ready: { icon: CheckCircle2, text: "Pronto offline", cls: "bg-success text-success-foreground" },
    installing: { icon: Loader2, text: "Preparando offline…", cls: "bg-warning text-warning-foreground" },
    disabled: { icon: WifiOff, text: "Offline desativado aqui", cls: "bg-secondary text-secondary-foreground" },
    unsupported: { icon: AlertTriangle, text: "Sem suporte offline", cls: "bg-destructive text-destructive-foreground" },
    error: { icon: AlertTriangle, text: "Erro no modo offline", cls: "bg-destructive text-destructive-foreground" },
  }[offline.status];
  const Icon = map.icon;
  return (
    <Link to="/arquivos" className={cn("inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold", map.cls)}>
      <Icon className={cn("size-3.5", offline.status === "installing" && "animate-spin")} aria-hidden />
      {map.text}
    </Link>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const path = useRouterState({ select: (s) => s.location.pathname });
  const screen = useRouterState({ select: (s) => s.location.state.__TSR_key ?? s.location.href });
  useScreenTop(screen);
  useEffect(installTopHistory, []);
  const { operator } = useApp();
  if (path === "/vistoria" || path === "/caminhada") return <main className="min-h-dvh">{children}</main>;
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="sticky top-0 z-20 flex items-center justify-between gap-2 bg-nav px-4 py-2.5 text-nav-foreground">
        <div className="min-w-0">
          <p className="text-base font-bold leading-tight">Assistente de Campo</p>
          <p className="truncate text-xs opacity-80">{operator ? `Agente de campo: ${operator.name}` : "Gragoatá Campo"}</p>
          <AppVersion />
        </div>
        <OfflineChip />
      </header>
      <main className="flex-1 pb-24">{children}</main>
      <nav aria-label="Navegação principal" className="fixed inset-x-0 bottom-0 z-30 border-t border-border bg-nav pb-[env(safe-area-inset-bottom)]">
        <ul className="mx-auto grid max-w-xl grid-cols-4">
          {TABS.map((t) => {
            const active = t.to === "/" ? path === "/" : path.startsWith(t.to);
            const Icon = t.icon;
            return (
              <li key={t.to}>
                <Link
                  to={t.to}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "flex min-h-16 flex-col items-center justify-center gap-1 text-xs font-semibold text-nav-foreground/75",
                    active && "text-accent",
                  )}
                >
                  <Icon className="size-6" aria-hidden />
                  {t.label}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
    </div>
  );
}

export function EmptyImport({ title = "Nenhuma missão ainda" }: { title?: string }) {
  return (
    <div className="mx-auto max-w-md px-6 py-12 text-center">
      <div className="mx-auto mb-5 flex size-20 items-center justify-center rounded-full bg-secondary">
        <FolderArchive className="size-10 text-primary" aria-hidden />
      </div>
      <h2 className="text-xl font-bold">{title}</h2>
      <p className="mt-2 text-muted-foreground">
        Importe o pacote de missões (.zip) que a coordenação gerou para você no computador.
      </p>
      <Link to="/" className="mt-6 inline-flex min-h-14 items-center justify-center rounded-xl bg-primary px-6 text-base font-semibold text-primary-foreground">
        Importar pacote de missões
      </Link>
    </div>
  );
}

