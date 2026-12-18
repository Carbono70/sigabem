import { HomologationNetworkError } from "./homologation";

function inputUrl(input: RequestInfo | URL): string {
  return typeof input === "string" || input instanceof URL ? String(input) : input.url;
}

/** Allow only same-origin HTTP(S), plus same-origin WS(S) for the local dev server. */
export function isHomologationUrlAllowed(value: string | URL, locationHref = window.location.href): boolean {
  try {
    const url = new URL(value, locationHref);
    const location = new URL(locationHref);
    if (url.protocol === "ws:" || url.protocol === "wss:") {
      const expected = location.protocol === "https:" ? "wss:" : "ws:";
      return url.protocol === expected && url.host === location.host;
    }
    return (url.protocol === "http:" || url.protocol === "https:") && url.origin === location.origin;
  } catch {
    return false;
  }
}

export function assertHomologationUrl(value: string | URL, locationHref = window.location.href): void {
  if (!isHomologationUrlAllowed(value, locationHref)) throw new HomologationNetworkError();
}

type BrowserWindow = Window & typeof globalThis;
const installed = new WeakSet<BrowserWindow>();

/**
 * Last browser boundary behind CSP: no direct fetch, XHR, WebSocket, EventSource
 * or beacon can escape to another origin. Returns a restore function for tests.
 */
export function installHomologationNetworkGuard(target: BrowserWindow = window): () => void {
  if (installed.has(target)) return () => {};
  installed.add(target);
  const restore: Array<() => void> = [];

  if (typeof target.fetch === "function") {
    const original = target.fetch;
    target.fetch = (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
      if (!isHomologationUrlAllowed(inputUrl(input), target.location.href)) {
        return Promise.reject(new HomologationNetworkError());
      }
      return original.call(target, input, init);
    };
    restore.push(() => { target.fetch = original; });
  }

  if (target.XMLHttpRequest) {
    const original = target.XMLHttpRequest.prototype.open;
    const invoke = original as unknown as (this: XMLHttpRequest, method: string, url: string, async: boolean, username: string | null, password: string | null) => void;
    target.XMLHttpRequest.prototype.open = function (
      this: XMLHttpRequest,
      method: string,
      url: string | URL,
      asyncFlag: boolean = true,
      username?: string | null,
      password?: string | null,
    ): void {
      assertHomologationUrl(url, target.location.href);
      invoke.call(this, method, String(url), asyncFlag, username ?? null, password ?? null);
    };
    restore.push(() => { target.XMLHttpRequest.prototype.open = original; });
  }

  if (target.navigator && typeof target.navigator.sendBeacon === "function") {
    const original = target.navigator.sendBeacon.bind(target.navigator);
    const ownDescriptor = Object.getOwnPropertyDescriptor(target.navigator, "sendBeacon");
    Object.defineProperty(target.navigator, "sendBeacon", {
      configurable: true,
      writable: true,
      value: (url: string | URL, data?: BodyInit | null): boolean => {
        if (!isHomologationUrlAllowed(String(url), target.location.href)) return false;
        return original(url, data);
      },
    });
    restore.push(() => {
      if (ownDescriptor) Object.defineProperty(target.navigator, "sendBeacon", ownDescriptor);
      else delete (target.navigator as { sendBeacon?: Navigator["sendBeacon"] }).sendBeacon;
    });
  }

  if (target.WebSocket) {
    const original = target.WebSocket;
    target.WebSocket = new Proxy(original, {
      construct(Constructor, args: ConstructorParameters<typeof WebSocket>) {
        assertHomologationUrl(String(args[0]), target.location.href);
        return Reflect.construct(Constructor, args) as WebSocket;
      },
    });
    restore.push(() => { target.WebSocket = original; });
  }

  if (target.EventSource) {
    const original = target.EventSource;
    target.EventSource = new Proxy(original, {
      construct(Constructor, args: ConstructorParameters<typeof EventSource>) {
        assertHomologationUrl(String(args[0]), target.location.href);
        return Reflect.construct(Constructor, args) as EventSource;
      },
    });
    restore.push(() => { target.EventSource = original; });
  }

  return () => {
    restore.reverse().forEach(fn => fn());
    installed.delete(target);
  };
}

