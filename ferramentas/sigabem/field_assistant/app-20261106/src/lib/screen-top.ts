import { useLayoutEffect } from "react";

/** The shell scrolls the document, not the map, camera or dialog viewports. */
export function resetScreenTop() {
  window.scrollTo({ top: 0, left: 0, behavior: "instant" });
}

/** Only committed screen identities may be keys; never form or persistence state. */
export function useScreenTop(screen: string, mounted = true) {
  useLayoutEffect(() => {
    if (mounted) resetScreenTop();
  }, [screen, mounted]);
}

/** Disable native restoration too, including documents resumed from BFCache. */
export function installTopHistory() {
  const previous = window.history.scrollRestoration;
  window.history.scrollRestoration = "manual";
  const resume = (event: PageTransitionEvent) => {
    if (!event.persisted) return;
    window.history.scrollRestoration = "manual";
    resetScreenTop();
  };
  window.addEventListener("pageshow", resume);
  return () => {
    window.removeEventListener("pageshow", resume);
    window.history.scrollRestoration = previous;
  };
}
