import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { ExecutionList } from "../components/tactile/ExecutionList";
import type { Work } from "../lib/tactile/db";
afterEach(cleanup);
it("trash opens confirmation separately; cancellation does not delete; explicit confirmation calls one ID",async()=>{
  const remove=vi.fn(async()=>{}),open=vi.fn();const work={id:"synthetic",state:"prepared",execution:{captured_at:"2026-11-07T10:00:00Z"}} as Work;
  render(<ExecutionList works={[work]} segment={3} disabled={false} onOpen={open} onDelete={remove}/>);
  fireEvent.click(screen.getByRole("button",{name:/Apagar vistoria/}));expect(open).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button",{name:"Cancelar"}));expect(remove).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button",{name:/Apagar vistoria/}));fireEvent.click(screen.getByRole("button",{name:"Apagar deste aparelho"}));
  await waitFor(()=>expect(remove).toHaveBeenCalledExactlyOnceWith("synthetic"));
});
