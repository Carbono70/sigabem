import type { ReactNode } from "react";
import { act } from "@testing-library/react";
import { renderToString } from "react-dom/server";
import { hydrateRoot } from "react-dom/client";
import { QueryClient } from "@tanstack/react-query";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Route } from "../routes/__root";

const state = vi.hoisted(() => ({ pathname: "/" }));
vi.mock("@tanstack/react-router", async original => ({
  ...await original<typeof import("@tanstack/react-router")>(),
  useRouterState: ({ select }: { select: (s: { location: { pathname: string } }) => unknown }) => select({ location: state }),
  useRouter: () => ({ history:{back:vi.fn()}, navigate:vi.fn() }),
  Outlet: () => null,
  Link: ({ children, to, activeOptions: _active, activeProps, inactiveProps: _inactive, ...props }: { children: ReactNode; to: string; activeOptions?: unknown; activeProps?: Record<string, unknown>; inactiveProps?: unknown }) => <a href={to} {...props} {...activeProps}>{children}</a>,
}));
vi.mock("@/lib/app-state", () => ({ AppStateProvider: ({ children }: { children: ReactNode }) => children, useApp: () => ({ session: null }) }));
vi.mock("@/lib/pwa-register", () => ({ setupServiceWorker: vi.fn() }));

afterEach(() => { vi.restoreAllMocks(); state.pathname = "/"; });

describe("shared static shell hydration", () => {
  it.each(["/anotacoes/editar", "/", "/mapa", "/mapas/selecionar", "/mapas/carregar", "/mapas/repositorio"])("hydrates the / shell at %s without recoverable errors", async pathname => {
    const Component = Route.options.component;
    if (!Component) throw new Error("Missing root component");
    vi.spyOn(Route, "useRouteContext").mockReturnValue({ queryClient: new QueryClient() });
    const container = document.createElement("div");
    document.body.append(container);
    state.pathname = "/";
    container.innerHTML = renderToString(<Component />);
    expect(container.querySelector('[aria-current], [data-status], a.active')).toBeNull();
    state.pathname = pathname;
    const onRecoverableError = vi.fn();
    let root: ReturnType<typeof hydrateRoot> | undefined;
    try {
      await act(async () => { root = hydrateRoot(container, <Component />, { onRecoverableError }); });
      expect(onRecoverableError).not.toHaveBeenCalled();
      const current=container.querySelectorAll('[aria-current="page"]');
      if(pathname==='/mapa'||pathname.startsWith('/mapas/')){expect(current).toHaveLength(1);expect(current[0]?.getAttribute('href')).toBe('/mapa');expect(container.querySelectorAll('nav [data-status="active"]')).toHaveLength(1);expect(container.querySelector('nav a.active')?.getAttribute('href')).toBe('/mapa');}
      if(pathname==='/'){expect(current).toHaveLength(1);expect(current[0]?.getAttribute('href')).toBe('/');}
      // Also exercise subsequent SPA navigation using the same hydrated root.
      state.pathname = pathname === "/" ? "/anotacoes/editar" : "/";
      await act(async () => { root?.render(<Component />); });
      expect(onRecoverableError).not.toHaveBeenCalled();
    } finally {
      await act(async () => { root?.unmount(); });
      container.remove();
    }
  });
});
