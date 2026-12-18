import { createRef, useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { ConditionsStep } from "../components/tactile/ConditionsStep";
import { CONDITION_OPTIONS, normalizeNominalDimension } from "../lib/tactile/flow";
import type { Execution, Mission } from "../lib/tactile/contract";

afterEach(cleanup);
const mission = { tile_cm: 30 } as Mission;
function mount(answers: Record<string, string> = { tile_size_source: "measured" }) {
  const change = vi.fn();
  const ref = createRef<{ commit: () => boolean }>();
  function Harness() {
    const [execution, setExecution] = useState({ answers, occurrences: [], media: [], note: "" } as unknown as Execution);
    return <ConditionsStep ref={ref} mission={mission} execution={execution} disabled={false} photos={[]} onPhoto={async () => "discarded"} onChange={e => { change(e); setExecution(e); }} />;
  }
  render(<Harness />);

  return { change, ref };
}
describe("Canonical condition and transient nominal dimension", () => {
  it("uses exactly the agreed condition values", () => {
    expect(CONDITION_OPTIONS.map(([value]) => value)).toEqual(["good", "regular", "bad", "blocked", "unknown"]);
  });
  it("keeps an unknown legacy condition without changing the saved answer", () => {
    const { change } = mount({ condition: "damaged" });
    expect(screen.getByLabelText("Conservação")).toHaveValue("damaged");
    expect(change).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText("Conservação"), { target: { value: "regular" } });
    expect(change.mock.lastCall?.[0].answers.condition).toBe("regular");
  });
  it.each([{ prefixes: ["2", "25", "25,", "25,5"] }, { prefixes: ["5"] }])("retains every typed prefix and commits only on blur", ({ prefixes }) => {
    const { change } = mount();
    const input = screen.getByLabelText("Dimensão no avanço (cm)");
    for (const text of prefixes) {
      fireEvent.change(input, { target: { value: text } });
      expect(input).toHaveValue(text);
      expect(change).not.toHaveBeenCalled();
    }
    fireEvent.blur(input);
    expect(change.mock.lastCall?.[0].answers.tile_size_cm).toBe(prefixes.length === 1 ? "5" : "25.5");
  });
  it("blocks confirmation of invalid final input and never persists it or loses it", () => {
    const { change, ref } = mount({ tile_size_source: "measured", tile_size_cm: "30" });
    const input = screen.getByLabelText("Dimensão no avanço (cm)");
    fireEvent.change(input, { target: { value: "2" } });
    fireEvent.blur(input);
    expect(input).toHaveValue("2");
    act(() => { expect(ref.current?.commit()).toBe(false); });
    expect(change).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toBeInTheDocument();
  });
  it("unknown source discards pending dimension and omits its value", () => {
    const { change, ref } = mount({ tile_size_source: "measured", tile_size_cm: "30" });
    fireEvent.change(screen.getByLabelText("Dimensão no avanço (cm)"), { target: { value: "2" } });
    fireEvent.change(screen.getByLabelText("Origem da dimensão"), { target: { value: "unknown" } });
    expect(change.mock.lastCall?.[0].answers).toEqual({ tile_size_source: "unknown" });
    expect(ref.current?.commit()).toBe(true);
  });
  it("normalizes comma/decimal and rejects incomplete or out-of-range final values", () => {
    expect(normalizeNominalDimension("25,5")).toBe("25.5");
    expect(normalizeNominalDimension("5")).toBe("5");
    expect(normalizeNominalDimension("25.")).toBeNull();
    expect(normalizeNominalDimension("2")).toBeNull();
    expect(normalizeNominalDimension("101")).toBeNull();
  });
});
