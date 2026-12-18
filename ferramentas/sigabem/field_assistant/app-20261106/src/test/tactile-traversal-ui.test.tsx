import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useEffect } from "react";
import { PreparedTraversal } from "../components/tactile/PreparedTraversal";
import { TraversalController } from "../lib/tactile/traversal-controller";
import type { TraversalDraft } from "../lib/tactile/traversal-model";
afterEach(() => { cleanup(); vi.restoreAllMocks(); });
function fixture() {
  const row: TraversalDraft = { id: "synthetic", execution_id: "synthetic", version: 1, revision: 0, plan: { version: 1, captureMode: "express", traversalMode: "sequence", segments: [{ id: "a", revision: 1, label: "Segmento A", direction: "A-B" }, { id: "b", revision: 1, label: "Segmento B", direction: "B-A" }] }, located: false, screen: { kind: "locate" }, takes: [], evidence: {}, state: "draft" };
  let active = false, time = 0;
  const stop = vi.fn(async () => { active = false; });
  const controller = new TraversalController(row, { observe: () => active ? { media_id: "video", media_t_ms: time, observed_at: "2026-11-07T22:30:00Z" } : null, stop }, () => {}, {
    read: async () => row,
    update: async (_, revision, edit) => ({ ...edit(controller.draft), revision: revision + 1 }),
  });
  const mounted = vi.fn(), unmounted = vi.fn();
  function Camera() { useEffect(() => { mounted(); return unmounted; }, []); return <video aria-label="Câmera contínua" />; }
  const ready = vi.fn();
  render(<PreparedTraversal controller={controller} camera={<Camera />} renderMap={s => <div aria-label="Mapa offline">{s.label}</div>} renderEvidence={() => <div>Formulário completo</div>} startTake={async () => { active = true; }} confirmVideo={async () => {}} renderVideo={id => <video aria-label={`Vídeo ${id}`} />} onReady={ready} />);
  return { controller, stop, mounted, unmounted, ready, tick: (n: number) => { time = n; } };
}
it("express executes locate/film/review, preserves camera mount across passages, and prevents tab bypass without scrolling", async () => {
  const scroll = vi.spyOn(window, "scrollTo"); const f = fixture();
  const initial = scroll.mock.calls.length;
  fireEvent.click(screen.getByRole("button", { name: "Revisar" }));
  await screen.findByRole("alert"); expect(scroll).toHaveBeenCalledTimes(initial);
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Localizar");
  fireEvent.click(screen.getByRole("button", { name: "Localizei o início" }));
  await waitFor(() => expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Filmar"));
  fireEvent.click(screen.getByRole("button", { name: /^Gravar$/ }));
  await screen.findByRole("button", { name: "Próximo segmento" });
  const filmScroll = scroll.mock.calls.length; f.tick(500);
  fireEvent.click(screen.getByRole("button", { name: "Próximo segmento" }));
  await screen.findByRole("button", { name: "Encerrar percurso" });
  expect(f.mounted).toHaveBeenCalledOnce(); expect(f.unmounted).not.toHaveBeenCalled();
  expect(scroll).toHaveBeenCalledTimes(filmScroll); expect(f.stop).not.toHaveBeenCalled();
  f.tick(1000); fireEvent.click(screen.getByRole("button", { name: "Encerrar percurso" }));
  await screen.findByRole("button", { name: "Aceitar vídeo" });
  fireEvent.click(screen.getByRole("button", { name: "Aceitar vídeo" }));
  await screen.findByRole("button", { name: "Vídeo aceito" });
  fireEvent.click(screen.getByRole("button", { name: "Continuar" }));
  await waitFor(() => expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Revisar"));
  expect(screen.queryByText("Formulário completo")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Salvar vistoria" }));
  await waitFor(() => expect(f.ready).toHaveBeenCalledOnce()); expect(f.stop).toHaveBeenCalledOnce();
});
