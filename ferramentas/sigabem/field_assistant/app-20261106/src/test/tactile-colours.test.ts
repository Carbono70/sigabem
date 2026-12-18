import { expect, it } from "vitest";
import { COLOURS, colourMode, customColour } from "../lib/tactile/colours";
it("stores exactly named reference colours without RGB in payload",()=>{expect([...COLOURS]).toEqual(["vermelho","amarelo","azul","laranja","verde","lilás","rosa/pink","marrom","preto","cinza escuro","branco","bege"]);});
it("custom and legacy strings are not silently mapped",()=>{expect(colourMode("amarela")).toBe("custom");expect(customColour("amarela especial")).toBe("amarela especial");expect(customColour("x".repeat(81))).toHaveLength(80);});
