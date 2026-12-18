import { afterEach, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { OccurrencePhoto } from "../components/tactile/OccurrencePhoto";
import { OccurrencePhotoSelection, type PhotoResult } from "../lib/tactile/occurrence-photo";
import { Capture } from "../lib/tactile/capture";
import type { SensorSession } from "../lib/tactile/sensors";
afterEach(()=>{cleanup();vi.unstubAllGlobals();});
function deferred<T>() { let resolve:(value:T)=>void=()=>{};const promise=new Promise<T>(r=>{resolve=r;});return {promise,resolve}; }
function setup() {
  const wait=deferred<void>(), select=vi.fn(), close=vi.fn();
  const capture=vi.fn(async (current:()=>boolean):Promise<PhotoResult>=>{await wait.promise;if(!current())return "discarded";select(["new"]);return "selected";});
  const mounted=render(<OccurrencePhoto index={0} ids={[]} urls={{}} disabled={false} onSelect={select} onPreview={async()=>{}} onCapture={capture} onFile={async()=>"discarded"} onClose={close}/>);
  fireEvent.click(screen.getByRole("button",{name:"Fotografar ocorrência agora"}));
  return {wait,select,close,capture,...mounted};
}
it("deferred photo synchronously blocks double dispatch, shows pending and cannot override without-photo choice",async()=>{
  const s=setup();const button=screen.getByRole("button",{name:"Fotografar ocorrência 1"});
  act(()=>{fireEvent.click(button);fireEvent.click(button);});
  expect(s.capture).toHaveBeenCalledTimes(1);expect(button).toBeDisabled();expect(screen.getByText(/Novo disparo indisponível/)).toBeVisible();
  fireEvent.click(screen.getByRole("button",{name:"Continuar sem foto"}));expect(s.select).toHaveBeenLastCalledWith([]);expect(s.close).toHaveBeenCalled();
  await act(async()=>s.wait.resolve());expect(s.select).toHaveBeenCalledTimes(1);expect(screen.queryByText(/Nova foto selecionada/)).toBeNull();
  expect(screen.getByRole("button",{name:"Fotografar ocorrência agora"})).not.toBeDisabled();
});
it("unmount invalidates late selection and closes the preview",async()=>{
  const s=setup();fireEvent.click(screen.getByRole("button",{name:"Fotografar ocorrência 1"}));s.unmount();expect(s.close).toHaveBeenCalled();
  await act(async()=>s.wait.resolve());expect(s.select).not.toHaveBeenCalled();
});
it("closing camera invalidates capture without announcing success",async()=>{
  const s=setup();fireEvent.click(screen.getByRole("button",{name:"Fotografar ocorrência 1"}));fireEvent.click(screen.getByRole("button",{name:"Fechar câmera"}));
  await act(async()=>s.wait.resolve());expect(s.select).not.toHaveBeenCalled();expect(screen.queryByText(/Nova foto selecionada/)).toBeNull();
});
it("explicit discarded result never announces capture success",async()=>{
  render(<OccurrencePhoto index={0} ids={[]} urls={{}} disabled={false} onSelect={()=>{}} onPreview={async()=>{}} onCapture={async()=>"discarded"} onFile={async()=>"discarded"}/>);
  fireEvent.click(screen.getByRole("button",{name:"Fotografar ocorrência agora"}));await act(async()=>fireEvent.click(screen.getByRole("button",{name:"Fotografar ocorrência 1"})));
  expect(screen.getByText("Nenhuma nova foto selecionada.")).toBeVisible();expect(screen.queryByText(/Nova foto selecionada/)).toBeNull();
});
it("retake revision supersedes the previous token and cannot start twice",()=>{
  const s=new OccurrencePhotoSelection(), first=s.begin();expect(first?.()).toBe(true);expect(s.begin()).toBeNull();s.invalidate();expect(first?.()).toBe(false);s.finish();const second=s.begin();expect(second?.()).toBe(true);expect(first?.()).toBe(false);
});
it("preview tracks stop after close, but active recorder tracks stay untouched",()=>{
  const c=new Capture("synthetic",{} as SensorSession,()=>{}),stop=vi.fn();
  c.stream={getTracks:()=>[{stop}]} as unknown as MediaStream;c.closePreview();expect(stop).toHaveBeenCalledTimes(1);expect(c.stream).toBeNull();
  c.stream={getTracks:()=>[{stop}]} as unknown as MediaStream;c.recorder={state:"recording"} as MediaRecorder;c.closePreview();expect(stop).toHaveBeenCalledTimes(1);expect(c.stream).not.toBeNull();
});
it("pending camera permission resolving after close stops newly obtained tracks",async()=>{
  const wait=deferred<MediaStream>(),stop=vi.fn(), c=new Capture("synthetic",{} as SensorSession,()=>{});
  vi.stubGlobal("isSecureContext",true);vi.stubGlobal("navigator",{mediaDevices:{getUserMedia:()=>wait.promise}});
  const preview=c.preview(document.createElement("video"));c.closePreview();wait.resolve({getTracks:()=>[{stop}]} as unknown as MediaStream);await preview;
  expect(stop).toHaveBeenCalledTimes(1);expect(c.stream).toBeNull();
});
