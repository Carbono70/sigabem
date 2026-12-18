import { cleanup, fireEvent, render, screen, act, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { schemePlane, schemeViewport, normalizedFromPlane, gridCellAt, validateReviewScheme } from "../lib/review/scheme";
import { schemeJson, schemeManifest } from "./review-scheme-fixture";
import { ReviewContextLine } from "../components/review-context";
import { loadSender, saveSender } from "../lib/review/sender";
import { useSender } from "../lib/review/use-sender";
import { Route as PreferencesRoute } from "../routes/preferencias";
import { Route as ListRoute } from "../routes/anotacoes.index";
import type { ReactNode } from "react";
import type { ReviewAnnotation } from "../lib/review/model";
import { DEFAULT_PREFS } from "../lib/prefs";

const mocks = vi.hoisted(() => ({ app: vi.fn(), session: vi.fn(), list: vi.fn() }));
vi.mock("@/lib/app-state", () => ({ useApp: mocks.app }));
vi.mock("@/integrations/homologation/client", () => ({ supabase: { auth: { getSession: mocks.session } } }));
vi.mock("@/lib/review/store", () => ({ reviewStore: () => ({ list: mocks.list }) }));
vi.mock("@tanstack/react-router", async orig => ({ ...await orig<typeof import("@tanstack/react-router")>(), Link: ({ children }: {children: ReactNode}) => <a>{children}</a> }));
vi.mock("@/components/flow-ui", () => ({ Back: () => null, FlowTitle: ({children}: {children: ReactNode}) => <h1>{children}</h1> }));
afterEach(() => { cleanup(); localStorage.clear(); vi.clearAllMocks(); });
function scheme() {
  const m = schemeManifest(); const result = validateReviewScheme({ ...schemeJson(m), extent: [-43.1337077,-22.899225,-43.13272627327637,-22.8985597] }, {route_id:"grouped",scheme_id:"grouped-review",scheme_version:"proposal-1",path:"review/grouped.json",sha256:"a".repeat(64)}, m);
  if (!result.ok) throw new Error(result.errors.join(" ")); return result.scheme;
}
const context = { package_id:"p",package_version:"1",route_id:"r",route_title:"real",origin_name:"Entrada do Bloco A",destination_name:"Entrada do Bloco B",section:{id:"s",title:"real",ordinal:1},reading_mode:"trecho" as const,instructions:[{id:"i",text:"Texto importado"}],consult_index:0,confirmed_index:0,captured_at:"2026-11-06T21:59:00Z" };
const annotation: ReviewAnnotation = { id:"a",user_id:"A",category:"observation",description:"Anotação",context,created_at:context.captured_at,updated_at:context.captured_at,persistence:"unknown",location_scheme:null,photos:[] };
describe("physical plane and stable section scale", () => {
  it("undoes independently normalized geographic axes with uniform physical x/y scale", () => {
    const s = scheme(); const p = schemePlane(s);
    const dx = s.extent[2]-s.extent[0]; const dy = s.extent[3]-s.extent[1]; const cos = Math.cos((s.extent[1]+s.extent[3])/2*Math.PI/180);
    expect(p.ratio).toBeCloseTo(1.3589108, 7); expect(p.known).toBe(true);
    expect(p.width/(dx*cos)).toBeCloseTo(p.height/dy, 6);
  });
  it("uses metric spans only for known projections and declares unknown fallback", () => {
    const s = scheme(); expect(schemePlane({...s,coordinate_system:{id:"EPSG:31983",axis_order:["easting","northing"]},extent:[100,200,400,300]})).toMatchObject({ratio:3,known:true});
    expect(schemePlane({...s,coordinate_system:{id:"unknown",axis_order:["x","y"]}})).toMatchObject({ratio:1,known:false});
  });
  it("section windows have global scales 2,3,6 independent of segment bbox", () => {
    const s = scheme(); const p = schemePlane(s);
    const short = {...s,segments:s.segments.map(seg=>({...seg,normalized_geometry:[[.45,.45],[.46,.46]] as [number,number][]}))};
    for (const z of [1,1.5,3]) {
      const v = schemeViewport(s,new Set(["seg-1"]),true,z); const other = schemeViewport(short,new Set(["seg-1"]),true,z);
      expect(v[2]).toBe(p.width/(2*z)); expect(v[3]).toBe(p.height/(2*z)); expect(other.slice(2)).toEqual(v.slice(2));
      expect(v[2]/v[3]).toBeCloseTo(p.ratio,10);
    }
    expect(schemeViewport(s,new Set(["seg-1"]),false,3)).toEqual([0,0,p.width,p.height]);
  });
  it("C4 inverse plane mapping stays global across zoom, pan and views", () => {
    const s = scheme(); const p = schemePlane(s); const u = .3125, v = .4375;
    for (const section of [true,false]) for (const z of [1,1.5,3]) {
      const window = schemeViewport(s,new Set(["seg-1"]),section,z); const screenScale = 390/window[2];
      const screenX = (u*p.width-window[0])*screenScale; const screenY = (v*p.height-window[1])*screenScale;
      const uv = normalizedFromPlane(s,screenX/screenScale+window[0],screenY/screenScale+window[1]);
      expect(gridCellAt(s.grid,...uv).label).toBe("C4");
    }
  });
});
it("disclosure reveals the complete identification and imported text without changing snapshot", () => {
  render(<ReviewContextLine context={context} />);
  const title = `Anotação: ${context.origin_name} - ${context.destination_name} - trecho ${context.section.ordinal}`;
  expect(screen.getByRole("heading", { name: title })).toBeVisible();
  const identification = screen.getByText(title, { exact: true });
  expect(identification).not.toBeVisible();
  expect(screen.getByText("Texto importado")).not.toBeVisible();
  fireEvent.click(screen.getByRole("button",{name:"Abrir roteiro"}));
  expect(identification).toBeVisible();
  expect(screen.getByRole("button", { name: "Fechar roteiro" })).toHaveAttribute("aria-expanded", "true");
  expect(screen.getByText("Texto importado")).toBeVisible();
  fireEvent.click(screen.getByRole("button",{name:"Fechar roteiro"}));
  expect(identification).not.toBeVisible();
  expect(screen.getByRole("button", { name: "Abrir roteiro" })).toHaveAttribute("aria-expanded", "false");
  expect(screen.getByText("Texto importado")).not.toBeVisible(); expect(context.section.ordinal).toBe(1);
});
it("Preferences saves the same per-account name read by the list and preserves it on reset", async () => {
  mocks.session.mockResolvedValue({data:{session:null}}); mocks.list.mockResolvedValue([annotation]);
  const confirm = vi.fn().mockResolvedValue(true); const setPrefs = vi.fn();
  mocks.app.mockReturnValue({prefs:DEFAULT_PREFS,setPrefs,confirm,repositoryUserId:"A",reviewAccess:"write",reviewEnabled:true,ready:true,pkg:null});
  const P = PreferencesRoute.options.component; const L = ListRoute.options.component; if (!P || !L) throw new Error("route");
  const view = render(<P />); await screen.findByLabelText("Nome");
  fireEvent.change(screen.getByLabelText("Nome"),{target:{value:"Ricardo"}}); fireEvent.click(screen.getByRole("button",{name:"Salvar nome"}));
  expect(loadSender("A")).toBe("Ricardo"); expect(loadSender("B")).toBe("");
  fireEvent.click(screen.getByRole("button",{name:"Restaurar preferências"})); await waitFor(()=>expect(setPrefs).toHaveBeenCalled()); expect(loadSender("A")).toBe("Ricardo");
  view.unmount(); render(<L />); expect(await screen.findByLabelText("Seu nome para identificar o envio")).toHaveValue("Ricardo");
});
it("switching accounts hides the old sender immediately and ignores late metadata", async () => {
  let resolve: ((v: unknown) => void) | undefined; mocks.session.mockImplementation(()=>new Promise(r=>{resolve=r;}));
  saveSender("B","Bia");
  function Probe({owner}: {owner:string|null}) {const s = useSender(owner); return <input aria-label="sender" value={s.name} readOnly />;}
  const view = render(<Probe owner="A" />); view.rerender(<Probe owner="B" />);
  await act(async()=>resolve?.({data:{session:{user:{id:"A",user_metadata:{full_name:"Ana"}}}}}));
  expect(screen.getByLabelText("sender")).toHaveValue("Bia"); view.rerender(<Probe owner={null} />); expect(screen.getByLabelText("sender")).toHaveValue("");
});
it("normal mode never exposes Name even signed in, hiding it preserves the per-account preference", async () => {
  mocks.session.mockResolvedValue({data:{session:null}}); mocks.list.mockResolvedValue([]);
  saveSender("A","Ricardo");
  const P = PreferencesRoute.options.component; if (!P) throw new Error("route");
  const app = {prefs:DEFAULT_PREFS,setPrefs:vi.fn(),confirm:vi.fn(),repositoryUserId:"A",reviewAccess:"write",reviewEnabled:false,ready:true,pkg:null};
  mocks.app.mockReturnValue(app); const view=render(<P />);
  expect(screen.queryByLabelText("Nome")).toBeNull(); expect(loadSender("A")).toBe("Ricardo");
  mocks.app.mockReturnValue({...app,reviewEnabled:true}); view.rerender(<P />);
  expect(await screen.findByLabelText("Nome")).toHaveValue("Ricardo");
  mocks.app.mockReturnValue({...app,reviewEnabled:true,reviewAccess:"read"}); view.rerender(<P />);
  expect(screen.queryByLabelText("Nome")).toBeNull(); expect(loadSender("A")).toBe("Ricardo");
});
