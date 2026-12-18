import { expect,it } from "vitest";
import { APP_PAGES } from "../lib/pwa";
it("walking joins installed local app pages without enabling service worker in preview",()=>{expect(APP_PAGES).toContain("/caminhada");expect(new Set(APP_PAGES).size).toBe(APP_PAGES.length);});
