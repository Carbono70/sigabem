import { render, fireEvent, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { SchemeMarker } from "../components/review-scheme";
import { validateReviewScheme } from "../lib/review/scheme";
import { schemeJson, schemeManifest } from "./review-scheme-fixture";

describe("validated scheme drawing", () => {
  it("draws contextual branches, real endpoint titles and direction without changing grid on zoom", () => {
    const m = schemeManifest();
    const checked = validateReviewScheme({ ...schemeJson(m), context_segments: [{ segment_id: "branch-1", normalized_geometry: [[0.4, 0.6], [0.8, 0.8]] }] }, { route_id: "grouped", scheme_id: "grouped-review", scheme_version: "proposal-1", path: "review/grouped.json", sha256: "a".repeat(64) }, m);
    if (!checked.ok) throw new Error(checked.errors.join(" "));
    const onChange = vi.fn();
    render(<SchemeMarker scheme={checked.scheme} schemeSha256={"a".repeat(64)} highlightSegmentIds={new Set(["seg-1"])} value={null} onChange={onChange} description="" />);
    const svg = screen.getByRole("img");
    // Geometry and direction must reach the actual drawing, not merely the legend.
    expect(svg.querySelector(".scheme-context")?.getAttribute("points")).toBe("40,60 80,80");
    expect(svg.querySelectorAll("polyline[marker-end]")).toHaveLength(3);
    expect(svg.querySelector(".scheme-segment-current")?.getAttribute("points")).toBe("10,90 40,60");
    expect(svg.textContent).toContain("Sintético A");
    expect(svg.textContent).toContain("Sintético B");
    fireEvent.change(screen.getByLabelText("Coluna"), { target: { value: "2" } });
    fireEvent.change(screen.getByLabelText("Linha"), { target: { value: "3" } });
    fireEvent.click(screen.getByRole("button", { name: "Zoom 2×" }));
    fireEvent.click(screen.getByRole("button", { name: "Marcar área da célula C4" }));
    expect(onChange).toHaveBeenCalledWith(expect.objectContaining({ cell: "C4", position_normalized: null, uncertainty: { kind: "cell_area", normalized_bounds: [0.25, 0.375, 0.375, 0.5] } }));
  });
});
