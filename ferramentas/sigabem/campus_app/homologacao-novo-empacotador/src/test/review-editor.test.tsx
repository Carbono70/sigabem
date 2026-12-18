import type { ReactNode } from "react";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Route } from "../routes/anotacoes.editar";
import type { ReviewAnnotation, ReviewContext } from "../lib/review/model";

const mocks = vi.hoisted(() => ({ app: vi.fn(), put: vi.fn(), get: vi.fn(), prepare: vi.fn(), navigate: vi.fn(), blocker: vi.fn() }));
vi.mock("@/lib/app-state", () => ({ useApp: mocks.app }));
vi.mock("@/lib/review/store", () => ({ reviewStore: () => ({ put: mocks.put, get: mocks.get, getScheme: async () => null }) }));
vi.mock("@/lib/review/use-sender", () => ({ useSender: () => ({ name: "Ricardo", setName: vi.fn(), remember: vi.fn() }) }));
vi.mock("@/components/review-send", () => ({ prepareReviewFile: mocks.prepare, SenderField: () => null, ReviewSendPanel: () => <h2>Arquivo pronto</h2> }));
vi.mock("@tanstack/react-router", async orig => ({ ...await orig<typeof import("@tanstack/react-router")>(), useNavigate: () => mocks.navigate, useBlocker: mocks.blocker, Link: ({children}: {children: ReactNode}) => <a>{children}</a> }));
const context: ReviewContext = { package_id: "p", package_version: "1", route_id: "r", route_title: "Título real", origin_name: "Entrada real", destination_name: "Biblioteca real", section: {id:"sec",title:"Seção real",ordinal:2}, reading_mode: "trecho", instructions: [{id:"i",text:"Siga o roteiro real"}], consult_index: 2, confirmed_index: 1, captured_at: "2026-11-06T20:00:00Z" };
const previous: ReviewAnnotation = {id:"old",user_id:"owner",category:"map_error",description:"Relato antigo",created_at:context.captured_at,updated_at:context.captured_at,context,persistence:"unknown",location_scheme:null,photos:[]};
function open(id?: string) { vi.spyOn(Route,"useSearch").mockReturnValue(id ? {id} : {}); const Component = Route.options.component; if (!Component) throw new Error("component"); return render(<Component />); }
beforeEach(() => { mocks.app.mockReturnValue({ready:true,pkg:null,repositoryUserId:"owner",reviewAccess:"write",reviewEnabled:true,reviewCapture:context,setReviewCapture:vi.fn(),confirm:async()=>false}); mocks.put.mockResolvedValue(undefined); mocks.prepare.mockResolvedValue({file:{name:"file.zip"},url:"blob:test"}); });
afterEach(() => {cleanup();vi.restoreAllMocks();vi.clearAllMocks();});
describe("editor save and send", () => {
  it("canceling dirty navigation keeps the editor blocked", async () => {
    open(); await screen.findByLabelText("Descrição da anotação (obrigatória)");
    fireEvent.change(screen.getByLabelText("Descrição da anotação (obrigatória)"), { target: { value: "Alteração não salva" } });
    const blocker = mocks.blocker.mock.calls.at(-1)?.[0];
    expect(await blocker.shouldBlockFn()).toBe(true);
    expect(screen.getByLabelText("Descrição da anotação (obrigatória)")).toHaveValue("Alteração não salva");
    expect(blocker.enableBeforeUnload()).toBe(true);
  });
  it("quota failure preserves text, dirty blocker and never prepares an export", async () => {
    mocks.put.mockRejectedValue(new DOMException("Espaço insuficiente", "QuotaExceededError")); open();
    await screen.findByLabelText("Descrição da anotação (obrigatória)");
    fireEvent.click(screen.getByRole("radio",{name:/Ponto de interesse/})); fireEvent.change(screen.getByLabelText("Descrição da anotação (obrigatória)"),{target:{value:"Texto que precisa permanecer"}});
    fireEvent.click(screen.getByRole("button",{name:"Enviar agora"}));
    await screen.findByRole("alert"); expect(screen.getByLabelText("Descrição da anotação (obrigatória)")).toHaveValue("Texto que precisa permanecer"); expect(mocks.prepare).not.toHaveBeenCalled();
    const blocker = mocks.blocker.mock.calls.at(-1)?.[0]; expect(blocker.enableBeforeUnload()).toBe(true);
  });
  it("prepares only after save completes; rapid send cannot duplicate writes", async () => {
    let resolve: (()=>void) | undefined; mocks.put.mockImplementation(()=>new Promise<void>(r=>{resolve=r;})); open();
    await screen.findByLabelText("Descrição da anotação (obrigatória)"); fireEvent.click(screen.getByRole("radio",{name:/Outros/})); fireEvent.change(screen.getByLabelText("Descrição da anotação (obrigatória)"),{target:{value:"Observação real"}});
    fireEvent.click(screen.getByRole("button",{name:"Enviar agora"})); fireEvent.click(screen.getByRole("button",{name:"Enviar agora"}));
    expect(mocks.put).toHaveBeenCalledTimes(1); expect(mocks.prepare).not.toHaveBeenCalled(); expect(screen.getByLabelText("Descrição da anotação (obrigatória)")).toBeDisabled(); resolve?.();
    await screen.findByRole("heading",{name:"Arquivo pronto"}); expect(mocks.prepare).toHaveBeenCalledTimes(1); expect(mocks.prepare.mock.calls[0]?.[0].annotations[0].description).toBe("Observação real");
  });
  it("an export failure after save does not claim saving failed or erase the record", async () => {
    mocks.prepare.mockRejectedValue(new Error("Foto não suportada")); open(); await screen.findByLabelText("Descrição da anotação (obrigatória)"); fireEvent.click(screen.getByRole("radio",{name:/Outros/})); fireEvent.change(screen.getByLabelText("Descrição da anotação (obrigatória)"),{target:{value:"Observação"}}); fireEvent.click(screen.getByRole("button",{name:"Enviar agora"}));
    await waitFor(()=>expect(screen.getByRole("alert")).toHaveTextContent("Anotação salva, mas não foi possível preparar")); expect(mocks.put).toHaveBeenCalledTimes(1);
  });
  it("legacy map_error remains selected and saved unchanged", async () => {
    mocks.get.mockResolvedValue(previous); open("old"); await screen.findByLabelText("Descrição da anotação (obrigatória)"); expect(screen.getByRole("radio",{name:/Erro no mapa \(categoria anterior\)/})).toBeChecked();
    fireEvent.click(screen.getByRole("button",{name:"Salvar para depois"})); await waitFor(()=>expect(mocks.put).toHaveBeenCalled()); expect(mocks.put.mock.calls[0]?.[0].category).toBe("map_error"); expect(mocks.put.mock.calls[0]?.[0].context).toBe(context);
  });
});
