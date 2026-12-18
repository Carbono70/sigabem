import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { EvidenceList } from "../components/tactile/EvidenceList";
import type { MediaItem } from "../lib/tactile/db";
afterEach(cleanup);
const clip = { id: "clip", state: "saved", bytes: 100, record: { id: "clip", kind: "video", legibility: "unconfirmed" } } as MediaItem;
it("busy blocks confirmation until the operation finishes", () => {
  const confirm = vi.fn();
  const props = { media: [clip], urls: {}, direction: "A-B" as const, onConfirm: confirm, onRecover: vi.fn(), onExclude: vi.fn() };
  const view = render(<EvidenceList {...props} disabled disabledReason="Preparação pendente" />);
  const accept = screen.getByRole("button", { name: "Aceitar vídeo" });
  expect(accept).toBeDisabled(); fireEvent.click(accept); expect(confirm).not.toHaveBeenCalled();
  view.rerender(<EvidenceList {...props} disabled={false} />);
  fireEvent.click(screen.getByRole("button", { name: "Aceitar vídeo" })); expect(confirm).toHaveBeenCalledWith(clip);
});
it.each(["unconfirmed", "confirmed"] as const)("frozen %s offers no mutation actions", legibility => {
  const confirm = vi.fn(), recover = vi.fn(), exclude = vi.fn();
  render(<EvidenceList media={[{ ...clip, record: { ...clip.record, legibility } }]} urls={{}} direction="A-B" disabled readOnly onConfirm={confirm} onRecover={recover} onExclude={exclude} />);
  expect(screen.queryAllByRole("button")).toHaveLength(0);
  expect(confirm).not.toHaveBeenCalled(); expect(recover).not.toHaveBeenCalled(); expect(exclude).not.toHaveBeenCalled();
});
