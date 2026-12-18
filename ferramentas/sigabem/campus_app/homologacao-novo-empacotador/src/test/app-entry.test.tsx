import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppEntry, APP_ENTRY_DURATION_MS } from "../components/app-entry";

beforeEach(() => vi.useFakeTimers());
afterEach(() => { cleanup(); vi.useRealTimers(); vi.restoreAllMocks(); });

describe("application entrance", () => {
  it("holds the assembled logo before a 200ms zoom and never replays on route changes", () => {
    let mounts = 0;
    function Content({ label }: { label: string }) { mounts++; return <button>{label}</button>; }
    const view = render(<AppEntry><Content label="Início" /></AppEntry>);
    expect(view.container.querySelector(".app-entry")).toBeInTheDocument();
    expect(view.container.querySelector(".entry-content")).toHaveAttribute("inert");
    act(() => vi.advanceTimersByTime(960));
    expect(view.container.querySelector(".app-entry")).toBeInTheDocument();
    act(() => vi.advanceTimersByTime(APP_ENTRY_DURATION_MS - 960));
    expect(view.container.querySelector(".app-entry")).toBeNull();
    expect(view.container.querySelector(".entry-content")).not.toHaveAttribute("inert");
    expect(mounts).toBe(1);
    expect(screen.getByRole("button", { name: "Início" })).toBeVisible();
    view.rerender(<AppEntry><Content label="Preferências" /></AppEntry>);
    expect(view.container.querySelector(".app-entry")).toBeNull();
    expect(screen.getByRole("button", { name: "Preferências" })).toBeVisible();
  });

  it("sizes the zoom to fill the viewport from the central dot and responds to rotation", () => {
    const view = render(<AppEntry><button>Entrar</button></AppEntry>);
    const image = view.container.querySelector<HTMLImageElement>(".app-entry img")!;
    const scale = () => 1 + Number(image.style.getPropertyValue("--entry-zoom-increment"));
    const width = Math.min(innerWidth * .68, 280, innerHeight * .72 * 400 / 520);
    expect(scale() * 27 * width / 400).toBeGreaterThan(Math.hypot(innerWidth / 2, innerHeight / 2));
    vi.spyOn(image, "getBoundingClientRect").mockReturnValue({ width: 180 } as DOMRect);
    act(() => window.dispatchEvent(new Event("resize")));
    expect(image.style.getPropertyValue("--entry-zoom-shift")).toBe("27px");
    expect(scale() * 27 * 180 / 400).toBeGreaterThan(Math.hypot(innerWidth / 2, innerHeight / 2));
  });

  it("skips the opening entirely when reduced motion is requested", () => {
    vi.spyOn(window, "matchMedia").mockReturnValue({ matches: true } as MediaQueryList);
    const view = render(<AppEntry><button>Entrar</button></AppEntry>);
    expect(view.container.querySelector(".app-entry")).toBeNull();
    expect(view.container.querySelector(".entry-content")).not.toHaveAttribute("inert");
    expect(vi.getTimerCount()).toBe(0);
  });

  it("dismisses immediately if reduced motion is enabled during opening and cleans up", () => {
    let change: (event: MediaQueryListEvent) => void = () => {};
    const remove = vi.fn();
    vi.spyOn(window, "matchMedia").mockReturnValue({ matches: false, addEventListener: (_: string, callback: typeof change) => { change = callback; }, removeEventListener: remove } as unknown as MediaQueryList);
    const view = render(<AppEntry><button>Entrar</button></AppEntry>);
    act(() => change({ matches: true } as MediaQueryListEvent));
    expect(view.container.querySelector(".app-entry")).toBeNull();
    view.unmount();
    expect(remove).toHaveBeenCalled();
    expect(vi.getTimerCount()).toBe(0);
  });
});
