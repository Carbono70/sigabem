import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  Outlet,
  Link,
  createRootRouteWithContext,
  useRouter,
  HeadContent,
  Scripts,
  type ErrorComponentProps,
} from "@tanstack/react-router";
import { useEffect, type ReactNode } from "react";
import { Button } from "@/components/ui/button";

import appCss from "../styles.css?url";
import { reportLovableError } from "../lib/lovable-error-reporting";
import { AppStateProvider } from "../lib/app-state";
import { setupServiceWorker } from "../lib/pwa-register";
import { HomeLogoLink, TopNavigation } from "@/components/top-navigation";
import { HOMOLOGATION_BANNER, HOMOLOGATION_CSP, HOMOLOGATION_TITLE } from "@/lib/homologation";
import { installHomologationNetworkGuard } from "@/lib/homologation-network";
import { AppEntry } from "@/components/app-entry";

if (typeof window !== "undefined") installHomologationNetworkGuard();

function NotFoundComponent() {
  return (
    <div className="mx-auto max-w-xl p-6">
      <h1 className="text-2xl font-bold">Página não encontrada</h1>
      <Link to="/" className="btn-primary tap mt-4">Ir para Início</Link>
    </div>
  );
}

function ErrorComponent({ error, reset }: ErrorComponentProps) {
  const router = useRouter();
  useEffect(() => { reportLovableError(error, { boundary: "tanstack_root_error_component" }); }, [error]);
  return (
    <div className="mx-auto max-w-xl p-6" role="alert">
      <h1 className="text-xl font-semibold">Esta tela não carregou</h1>
      <Button className="mt-4" onClick={() => { router.invalidate(); reset(); }}>Tentar novamente</Button>
    </div>
  );
}

export const Route = createRootRouteWithContext<{ queryClient: QueryClient }>()({
  head: () => ({
    meta: [
      { charSet: "utf-8" },
      { httpEquiv: "Content-Security-Policy", content: HOMOLOGATION_CSP },
      { name: "viewport", content: "width=device-width, initial-scale=1, viewport-fit=cover" },
      { name: "robots", content: "noindex, nofollow" },
      { name: "theme-color", content: "#123D70" },
      { title: HOMOLOGATION_TITLE },
    ],
    links: [
      { rel: "preload", href: "/brand/sigabem-abertura.svg", as: "image", type: "image/svg+xml" },
      { rel: "stylesheet", href: appCss },
      { rel: "icon", href: "/favicon.ico", sizes: "any" },
      { rel: "icon", href: "/icons/favicon.svg", type: "image/svg+xml" },
      { rel: "manifest", href: "/manifest.webmanifest" },
      { rel: "apple-touch-icon", href: "/icons/apple-touch-icon.png", sizes: "180x180" },
    ],
  }),
  shellComponent: RootShell,
  component: RootComponent,
  notFoundComponent: NotFoundComponent,
  errorComponent: ErrorComponent,
});

function RootShell({ children }: { children: ReactNode }) {
  return (
    <html lang="pt-BR">
      <head><HeadContent /></head>
      <body>{children}<Scripts /></body>
    </html>
  );
}

function RootComponent() {
  const { queryClient } = Route.useRouteContext();
  useEffect(() => { void setupServiceWorker(); }, []);
  return (
    <AppEntry><QueryClientProvider client={queryClient}>
      <AppStateProvider>
        <a href="#conteudo" className="sr-only-focusable btn-primary tap">Pular para o conteúdo</a>
        <div className="app-shell flex min-h-screen flex-col">
          <aside className="homologation-banner" role="note" aria-label={HOMOLOGATION_BANNER}>
            <span className="homologation-banner-full" aria-hidden="true">{HOMOLOGATION_BANNER}</span>
            <span className="homologation-banner-compact" aria-hidden="true">Homologação</span>
          </aside>
          <header className="brand-header compact-brand"><div className="brand-inner"><HomeLogoLink><img src="/brand/sigabem-horizontal-inversa.svg" className="brand-logo" alt="" width={220} height={76} /></HomeLogoLink></div></header>
          <TopNavigation />
          <main id="conteudo" tabIndex={-1} className="app-main mx-auto w-full max-w-2xl flex-1">
            <Outlet />
          </main>

        </div>
      </AppStateProvider>
    </QueryClientProvider></AppEntry>
  );
}

