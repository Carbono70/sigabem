import { render, fireEvent, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { SchemeMarker } from "../components/review-scheme";
import { schemePlane, validateReviewScheme } from "../lib/review/scheme";
import { schemeJson, schemeManifest } from "./review-scheme-fixture";

describe("validated scheme drawing", () => {
  it("draws contextual branches, real endpoint titles and direction without changing grid on zoom", () => {
    const m = schemeManifest();
    const checked = validateReviewScheme({ ...schemeJson(m), context_segments: [{ segment_id: "branch-1", normalized_geometry: [[0.4, 0.6], [0.8, 0.8]] }] }, { route_id: "grouped", scheme_id: "grouped-review", scheme_version: "proposal-1", path: "review/grouped.json", sha256: "a".repeat(64) }, m);
    if (!checked.ok) throw new Error(checked.errors.join(" "));
    const onChange = vi.fn();
    render(<SchemeMarker scheme={checked.scheme} schemeSha256={"a".repeat(64)} highlightSegmentIds={new Set(["seg-1"])} value={null} onChange={onChange} description="" />);
    const svg = screen.getByRole("img");
    const plane = schemePlane(checked.scheme);
    // Geometry and direction must reach the actual drawing, not merely the legend.
    expect(svg.querySelector(".scheme-context")?.getAttribute("points")).toBe(`40,${.6*plane.height} 80,${.8*plane.height}`);
    expect(svg.querySelectorAll("polyline[marker-end]")).toHaveLength(3);
    expect(svg.querySelector(".scheme-segment-current")?.getAttribute("points")).toBe(`10,${.9*plane.height} 40,${.6*plane.height}`);
    expect(svg.textContent).toContain("Sintético A");
    expect(svg.textContent).toContain("Sintético B");
    fireEvent.change(screen.getByLabelText("Coluna"), { target: { value: "2" } });
    fireEvent.change(screen.getByLabelText("Linha"), { target: { value: "3" } });
    fireEvent.click(screen.getByRole("button", { name: "Zoom 1,5×" }));
    fireEvent.click(screen.getByRole("button", { name: "Selecionar célula C4" }));
    expect(onChange).toHaveBeenCalledWith(expect.objectContaining({ cell: "C4", position_normalized: null, uncertainty: { kind: "cell_area", normalized_bounds: [0.25, 0.375, 0.375, 0.5] } }));
    const marking = onChange.mock.calls[0]?.[0];
    fireEvent.click(screen.getByRole("button", { name: "Trajeto" }));
    expect(screen.queryByRole("button", { name: /Zoom/ })).toBeNull();
    for (const name of ["Trecho", "Zoom 1×", "Zoom 1,5×", "Zoom 3×"]) fireEvent.click(screen.getByRole("button", { name }));
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(marking.cell).toBe("C4"); expect(marking.position_normalized).toBeNull();
  });
});

