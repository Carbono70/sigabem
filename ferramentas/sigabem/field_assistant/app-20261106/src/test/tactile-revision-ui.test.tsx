import { useState } from "react";
import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { ColourPicker } from "../components/tactile/ColourPicker";
import { OccurrencePhoto } from "../components/tactile/OccurrencePhoto";
afterEach(cleanup);
it("colour selection keeps exact custom strings across remount without silent legacy conversion",()=>{
  const change=vi.fn();function Harness(){const [v,set]=useState("amarela legada");return <ColourPicker value={v} disabled={false} onChange={v=>{set(v);change(v);}}/>;}
  render(<Harness/>);expect(screen.getByLabelText("Outra cor (até 80 caracteres)")).toHaveValue("amarela legada");expect(change).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button",{name:/^azul$/}));expect(change).toHaveBeenLastCalledWith("azul");
  fireEvent.click(screen.getByRole("button",{name:/^Outra$/}));fireEvent.change(screen.getByLabelText("Outra cor (até 80 caracteres)"),{target:{value:"Custom persistida"}});expect(change).toHaveBeenLastCalledWith("Custom persistida");
  cleanup();render(<ColourPicker value="Custom persistida" disabled={true} onChange={change}/>);expect(screen.getByLabelText("Outra cor (até 80 caracteres)")).toHaveValue("Custom persistida");expect(screen.getByRole("button",{name:/^azul$/})).toBeDisabled();
});
it("occurrence selection and continuing without photo change links only, not originals",()=>{
  const select=vi.fn();render(<OccurrencePhoto index={0} ids={["old"]} urls={{old:"blob:synthetic"}} disabled={false} onSelect={select} onPreview={async()=>{}} onCapture={async()=>"discarded"} onFile={async()=>"discarded"}/>);
  fireEvent.click(screen.getByRole("button",{name:"Usar esta foto"}));expect(select).toHaveBeenLastCalledWith(["old"]);
  fireEvent.click(screen.getByRole("button",{name:"Continuar sem foto"}));expect(select).toHaveBeenLastCalledWith([]);
});
