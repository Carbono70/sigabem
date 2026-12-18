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
import { Home, Map as MapIcon, Settings, CircleHelp } from "lucide-react";
import { Button } from "@/components/ui/button";

import appCss from "../styles.css?url";
import { reportLovableError } from "../lib/lovable-error-reporting";
import { AppStateProvider } from "../lib/app-state";
import { setupServiceWorker } from "../lib/pwa-register";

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
      { name: "viewport", content: "width=device-width, initial-scale=1" },
      { name: "robots", content: "noindex, nofollow" },
      { name: "theme-color", content: "#4169E1" },
      { title: "SigaBem" },
    ],
    links: [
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

const NAV = [
  { to: "/", label: "Início", Icon: Home },
  { to: "/preferencias", label: "Preferências", Icon: Settings },
  { to: "/mapa", label: "Mapas", Icon: MapIcon },
] as const;

function RootComponent() {
  const { queryClient } = Route.useRouteContext();
  useEffect(() => { void setupServiceWorker(); }, []);
  return (
    <QueryClientProvider client={queryClient}>
      <AppStateProvider>
        <a href="#conteudo" className="sr-only-focusable btn-primary tap">Pular para o conteúdo</a>
        <div className="flex min-h-screen flex-col">
          <header className="brand-header">
            <div className="brand-inner"><Link to="/" aria-label="SigaBem, ir para Início" className="inline-block rounded-md"><img src="/brand/sigabem-horizontal-inversa.svg" className="brand-logo" alt="" width={220} height={76} /></Link><Link to="/ajuda" className="help-link tap"><CircleHelp aria-hidden className="size-6" /><span>Ajuda</span></Link></div>
          </header>
          <main id="conteudo" tabIndex={-1} className="app-main mx-auto w-full max-w-2xl flex-1">
            <Outlet />
          </main>
          <nav aria-label="Navegação principal" className="app-nav border-t-2 border-primary bg-card">
            <ul className="mx-auto grid max-w-2xl">
              {NAV.map(({ to, label, Icon }) => (
                <li key={to}>
                  <Link
                    to={to}
                    activeOptions={{ exact: to === "/" }}
                    className="tap flex flex-col items-center justify-center gap-0.5 px-1 py-2 text-sm font-semibold text-foreground "
                  >
                    <Icon aria-hidden className="nav-icon" />
                    <span>{label}</span>
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
        </div>
      </AppStateProvider>
    </QueryClientProvider>
  );
}
