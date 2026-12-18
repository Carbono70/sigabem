import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { MapRepository } from "@/components/map-repository";
import { PublishPage } from "@/routes/repositorio.publicar";
import { privateCatalog } from "@/lib/distribution-api";
import { publishBundle, type ReleaseRequest } from "@/lib/publisher-api";
import { homologationClient } from "@/integrations/homologation/client";
import { HOMOLOGATION_CSP, HOMOLOGATION_MESSAGE } from "@/lib/homologation";
import { installHomologationNetworkGuard, isHomologationUrlAllowed } from "@/lib/homologation-network";
import { DISTRIBUTION_CLOUD_URL, DISTRIBUTION_PUBLISHABLE_KEY, MAP_CATALOG_URL } from "@/lib/repository-config";

vi.mock("@tanstack/react-router", async original => ({
  ...await original<typeof import("@tanstack/react-router")>(),
  Link: ({ children }: { children: ReactNode }) => <a>{children}</a>,
}));
vi.mock("@/components/flow-ui", async original => ({
  ...await original<typeof import("@/components/flow-ui")>(),
  Back: () => null,
}));

afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

describe("homologation remote paths", () => {
  it("has no repository endpoint, catalog source or credential", () => {
    expect(DISTRIBUTION_CLOUD_URL).toBe("");
    expect(DISTRIBUTION_PUBLISHABLE_KEY).toBe("");
    expect(MAP_CATALOG_URL).toBe("");
    expect(HOMOLOGATION_CSP).toContain("connect-src 'self'");
    expect(HOMOLOGATION_CSP).toContain("form-action 'self'");
    expect(HOMOLOGATION_CSP).toContain("base-uri 'self'");
    expect(HOMOLOGATION_CSP).toContain("media-src 'self' blob:");
    expect(HOMOLOGATION_CSP).toContain("img-src 'self' blob: data:");
  });

  it("uses inert auth and mounts repository/publisher pages without any request", async () => {
    const fetcher = vi.fn();
    vi.stubGlobal("fetch", fetcher);
    const callback = vi.fn();
    const { data } = homologationClient.auth.onAuthStateChange(callback);
    await expect(homologationClient.auth.getSession()).resolves.toEqual({ data: { session: null }, error: null });
    expect(callback).not.toHaveBeenCalled();
    expect(() => data.subscription.unsubscribe()).not.toThrow();

    render(<><MapRepository /><PublishPage /></>);
    expect(screen.getAllByText(HOMOLOGATION_MESSAGE)).toHaveLength(2);
    expect(screen.queryByLabelText("E-mail")).toBeNull();
    expect(screen.queryByLabelText("Senha")).toBeNull();
    expect(screen.queryByRole("button", { name: /Entrar no repositório/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /Enviar e publicar/ })).toBeNull();
    expect(fetcher).not.toHaveBeenCalled();
  });

  it("fails closed before direct catalog and publisher transports", async () => {
    const fetcher = vi.fn<typeof fetch>();
    await expect(privateCatalog("not-a-real-token", undefined, fetcher)).rejects.toThrow("API privada HTTPS não configurada");
    const release: ReleaseRequest = {
      package_id: "local-only", package_version: "1", sha256: "a".repeat(64), bytes: 3,
      publication_status: "draft", map_name: "Local",
    };
    await expect(publishBundle(new Blob(["zip"]), release, "not-a-real-token", { fetcher })).rejects.toThrow("Cloud HTTPS não configurado");
    expect(fetcher).not.toHaveBeenCalled();
  });
});

describe("homologation browser network guard", () => {
  it("allows same-origin requests but blocks cross-origin fetch, XHR and beacon", async () => {
    const originalFetch = window.fetch;
    const originalBeacon = window.navigator.sendBeacon;
    const fetcher = vi.fn(async () => new Response("local"));
    const beacon = vi.fn(() => true);
    window.fetch = fetcher;
    Object.defineProperty(window.navigator, "sendBeacon", { configurable: true, value: beacon });
    const open = vi.spyOn(window.XMLHttpRequest.prototype, "open").mockImplementation(() => {});
    const restore = installHomologationNetworkGuard(window);
    try {
      await expect(window.fetch("https://production.example.test/auth/v1/token")).rejects.toThrow(HOMOLOGATION_MESSAGE);
      expect(() => new window.XMLHttpRequest().open("GET", "https://production.example.test/rest/v1/rpc/catalog")).toThrow(HOMOLOGATION_MESSAGE);
      expect(window.navigator.sendBeacon("https://production.example.test/collect", "x")).toBe(false);
      expect(fetcher).not.toHaveBeenCalled();
      expect(open).not.toHaveBeenCalled();
      expect(beacon).not.toHaveBeenCalled();

      await expect(window.fetch("/local-asset")).resolves.toBeTruthy();
      new window.XMLHttpRequest().open("GET", "/local-asset");
      expect(window.navigator.sendBeacon("/local-asset", "x")).toBe(true);
      expect(fetcher).toHaveBeenCalledTimes(1);
      expect(open).toHaveBeenCalledTimes(1);
      expect(beacon).toHaveBeenCalledTimes(1);
      expect(isHomologationUrlAllowed("wss://production.example.test", "https://sigabem-homologacao.lovable.app/")).toBe(false);
      expect(isHomologationUrlAllowed("wss://sigabem-homologacao.lovable.app/socket", "https://sigabem-homologacao.lovable.app/")).toBe(true);
    } finally {
      restore();
      window.fetch = originalFetch;
      Object.defineProperty(window.navigator, "sendBeacon", { configurable: true, value: originalBeacon });
    }
  });
});

