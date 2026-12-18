import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render } from "@testing-library/react";
import { installTopHistory, useScreenTop } from "../lib/screen-top";

afterEach(() => { cleanup(); vi.restoreAllMocks(); });
function Screen({ identity, ready = true, answer = "" }: { identity: string; ready?: boolean; answer?: string }) {
  useScreenTop(identity, ready);
  return <input value={answer} readOnly />;
}
describe("committed screens start at top, ordinary updates do not", () => {
  it("resets immediately on mount and each distinct screen, not answers/autosave/error rerenders", () => {
    const scroll = vi.spyOn(window, "scrollTo");
    const ui = render(<Screen identity="list" />);
    expect(scroll).toHaveBeenCalledExactlyOnceWith({ top: 0, left: 0, behavior: "instant" });
    ui.rerender(<Screen identity="list" answer="sensor/autosave" />);
    expect(scroll).toHaveBeenCalledTimes(1);
    for (const identity of ["execution:1", "start", "film", "end", "conditions", "review", "device", "review", "list"]) {
      ui.rerender(<Screen identity={identity} />);
    }
    expect(scroll).toHaveBeenCalledTimes(10);
    ui.rerender(<Screen identity="list" answer="blocked navigation" />);
    expect(scroll).toHaveBeenCalledTimes(10);
  });
  it("waits for the actual device/step screen to mount without moving input focus", () => {
    const scroll = vi.spyOn(window, "scrollTo");
    const ui = render(<Screen identity="conditions" ready={false} />);
    expect(scroll).not.toHaveBeenCalled();
    ui.rerender(<Screen identity="conditions" ready />);
    expect(scroll).toHaveBeenCalledTimes(1);
    const input = ui.getByRole("textbox"); input.focus();
    ui.rerender(<Screen identity="conditions" answer="25,5" />);
    expect(document.activeElement).toBe(input);
    expect(scroll).toHaveBeenCalledTimes(1);
  });
  it("uses manual browser history and resets only persisted pageshow, with cleanup", () => {
    const scroll = vi.spyOn(window, "scrollTo");
    window.history.scrollRestoration = "auto";
    const dispose = installTopHistory();
    expect(window.history.scrollRestoration).toBe("manual");
    window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: false }));
    expect(scroll).not.toHaveBeenCalled();
    window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: true }));
    expect(scroll).toHaveBeenCalledExactlyOnceWith({ top: 0, left: 0, behavior: "instant" });
    dispose();
    expect(window.history.scrollRestoration).toBe("auto");
    window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: true }));
    expect(scroll).toHaveBeenCalledTimes(1);
  });
});
