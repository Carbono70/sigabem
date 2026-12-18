import { act, renderHook, waitFor } from "@testing-library/react";
import { expect, it } from "vitest";
import { useOwnedLoad } from "../lib/review/use-owned";

function deferred<T>() { let resolve!: (v: T) => void; const promise = new Promise<T>(r => { resolve = r; }); return { promise, resolve }; }

it("late response for account A is never shown after switching to B", async () => {
  const calls = { A: deferred(), B: deferred() };
  const { result, rerender } = renderHook(({ owner }) => useOwnedLoad(owner, u => calls[u as "A" | "B"].promise), { initialProps: { owner: "A" as string | null } });
  rerender({ owner: "B" });
  await act(async () => { calls.A.resolve(["a-secret"]); });
  expect(result.current.data).toBeNull(); expect(result.current.loaded).toBe(false);
  await act(async () => { calls.B.resolve(["b-note"]); });
  await waitFor(() => expect(result.current.data).toEqual(["b-note"]));
  expect(result.current.isCurrent("A")).toBe(false);
});

it("logout hides already-loaded data immediately", async () => {
  const { result, rerender } = renderHook(({ owner }) => useOwnedLoad(owner, async () => ["mine"]), { initialProps: { owner: "A" as string | null } });
  await waitFor(() => expect(result.current.data).toEqual(["mine"]));
  rerender({ owner: null });
  expect(result.current.data).toBeNull(); expect(result.current.isCurrent("A")).toBe(false);
});

