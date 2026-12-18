import { useState } from "react";
import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { ConditionsStep } from "../components/tactile/ConditionsStep";
import { colourMode, customColour } from "../lib/tactile/colours";
import type { Execution, Mission } from "../lib/tactile/contract";
afterEach(cleanup);
function mount(answers: Record<string, string> = {}, disabled = false) {
  const change = vi.fn();
  function Harness() {
    const [e, set] = useState({ answers, occurrences: [], media: [], note: "" } as unknown as Execution);
    return <ConditionsStep mission={{ tile_cm: null } as Mission} execution={e} disabled={disabled} photos={[]} onPhoto={async () => "discarded"} onChange={next => { change(next.answers); set(next); }} />;
  }
  render(<Harness />);
  return { change, alert: within(screen.getByRole("group", { name: "Cor dos blocos de alerta" })), directional: within(screen.getByRole("group", { name: "Cor dos blocos direcionais" })) };
}
it("keeps type colours independent and never copies or overwrites generic history", () => {
  const { change, alert, directional } = mount({ colour: "amarela legada" });
  expect(change).not.toHaveBeenCalled();
  expect(alert.getByRole("button", { name: "Não sei informar" })).toHaveAttribute("aria-pressed", "false");
  expect(directional.getByRole("button", { name: "Não sei informar" })).toHaveAttribute("aria-pressed", "false");
  fireEvent.click(alert.getByRole("button", { name: "vermelho" }));
  expect(change).toHaveBeenLastCalledWith({ colour: "amarela legada", alert_colour: "vermelho" });
  fireEvent.click(directional.getByRole("button", { name: "Misturados" }));
  expect(change).toHaveBeenLastCalledWith({ colour: "amarela legada", alert_colour: "vermelho", directional_colour: "misturados" });
  fireEvent.click(alert.getByRole("button", { name: "Misturados" }));
  expect(change).toHaveBeenLastCalledWith({ colour: "amarela legada", alert_colour: "misturados", directional_colour: "misturados" });
});
it("keeps Outra inputs and unknown choices independent with exact 80 character limit", () => {
  const { change, alert, directional } = mount();
  fireEvent.click(alert.getByRole("button", { name: "Outra" }));
  fireEvent.click(directional.getByRole("button", { name: "Outra" }));
  const a = screen.getByLabelText("Outra cor dos blocos de alerta (até 80 caracteres)"), d = screen.getByLabelText("Outra cor dos blocos direcionais (até 80 caracteres)");
  fireEvent.change(a, { target: { value: "a".repeat(81) } });
  fireEvent.change(d, { target: { value: "Azul especial" } });
  expect(a).toHaveValue("a".repeat(80)); expect(d).toHaveValue("Azul especial");
  expect(customColour("a".repeat(81))).toBe("a".repeat(80));
  fireEvent.click(alert.getByRole("button", { name: "Não sei informar" }));
  expect(change).toHaveBeenLastCalledWith({ alert_colour: "unknown", directional_colour: "Azul especial" });
  expect(d).toHaveValue("Azul especial");
});
it("remounts mixed/custom frozen answers without writes or generic conversion", () => {
  expect(colourMode("misturados")).toBe("mixed");
  const { change, alert, directional } = mount({ colour: "Literal antiga", alert_colour: "misturados", directional_colour: "Cor local" }, true);
  expect(alert.getByRole("button", { name: "Misturados" })).toBeDisabled();
  expect(alert.getByRole("button", { name: "Misturados" })).toHaveAttribute("aria-pressed", "true");
  expect(directional.getByRole("button", { name: "Outra" })).toHaveAttribute("aria-pressed", "true");
  expect(screen.getByLabelText("Outra cor dos blocos direcionais (até 80 caracteres)")).toHaveValue("Cor local");
  expect(change).not.toHaveBeenCalled();
});
it("Outra immediately clears previous valid palette answer and whitespace remains incomplete",()=>{
  const {change,alert}=mount({alert_colour:"vermelho"});
  fireEvent.click(alert.getByRole("button",{name:"Outra"}));
  expect(change).toHaveBeenLastCalledWith({alert_colour:""});
  expect(alert.getByRole("button",{name:"vermelho"})).toHaveAttribute("aria-pressed","false");
  fireEvent.change(screen.getByLabelText("Outra cor dos blocos de alerta (até 80 caracteres)"),{target:{value:"   "}});
  expect(screen.getByRole("group",{name:"Cor dos blocos de alerta"})).toHaveAttribute("aria-invalid","true");
});
