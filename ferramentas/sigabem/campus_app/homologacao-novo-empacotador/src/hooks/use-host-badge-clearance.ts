import { useEffect, type RefObject } from "react";

export const HOST_BADGE_CLEARANCE_PROPERTY = "--host-badge-clearance";
const BADGE_IDS = ["lovable-badge-cta", "lovable-badge-close"] as const;
const BADGE_SELECTOR = BADGE_IDS.map(id => `#${id}`).join(",");

/** Reserve only the bottom band occupied by a visible, bottom-anchored hosting badge. */
export function measureHostBadgeClearance(root: ParentNode, viewportBottom: number): number {
  if (!Number.isFinite(viewportBottom)) return 0;
  let firstTop = Number.POSITIVE_INFINITY;
  for (const id of BADGE_IDS) {
    const element = root.querySelector<HTMLElement>(`#${id}`);
    if (!element) continue;
    const rect = element.getBoundingClientRect();
    const style = element.ownerDocument.defaultView?.getComputedStyle(element);
    const dimensions = [rect.top, rect.bottom, rect.width, rect.height];
    if (!dimensions.every(Number.isFinite) || rect.width <= 0 || rect.height <= 0) continue;
    if (!style || style.display === "none" || style.visibility === "hidden" || style.visibility === "collapse" || (style.opacity !== "" && Number(style.opacity) === 0)) continue;
    if (rect.bottom <= 0 || rect.top >= viewportBottom || rect.bottom > viewportBottom + 1 || viewportBottom - rect.bottom > 64) continue;
    firstTop = Math.min(firstTop, rect.top);
  }
  return Number.isFinite(firstTop) ? Math.max(0, Math.ceil(viewportBottom - firstTop)) : 0;
}

function containsBadge(node: Node): boolean {
  return node instanceof Element && (node.matches(BADGE_SELECTOR) || !!node.querySelector(BADGE_SELECTOR));
}

export function useHostBadgeClearance(ref: RefObject<HTMLElement | null>, enabled: boolean) {
  useEffect(() => {
    const element = ref.current;
    if (!enabled || !element) return;
    let frame: number | null = null;
    const update = () => {
      frame = null;
      if (!element.classList.contains("navigation-screen-with-arrival")) {
        element.style.removeProperty(HOST_BADGE_CLEARANCE_PROPERTY);
        return;
      }
      const viewport = window.visualViewport;
      const bottom = viewport ? viewport.offsetTop + viewport.height : window.innerHeight;
      const clearance = measureHostBadgeClearance(document, bottom);
      if (clearance > 0) element.style.setProperty(HOST_BADGE_CLEARANCE_PROPERTY, `${clearance}px`);
      else element.style.removeProperty(HOST_BADGE_CLEARANCE_PROPERTY);
    };
    const schedule = () => {
      if (frame === null) frame = window.requestAnimationFrame(update);
    };
    const observer = new MutationObserver(mutations => {
      const relevant = mutations.some(mutation => {
        if (mutation.target === element && mutation.attributeName === "class") return true;
        const target = mutation.target instanceof Element ? mutation.target : mutation.target.parentElement;
        if (target && (target.closest(BADGE_SELECTOR) || target.querySelector(BADGE_SELECTOR))) return true;
        return [...mutation.addedNodes, ...mutation.removedNodes].some(containsBadge);
      });
      if (relevant) schedule();
    });
    observer.observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ["class", "hidden", "style"] });
    window.addEventListener("resize", schedule);
    window.visualViewport?.addEventListener("resize", schedule);
    window.visualViewport?.addEventListener("scroll", schedule);
    update();
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", schedule);
      window.visualViewport?.removeEventListener("resize", schedule);
      window.visualViewport?.removeEventListener("scroll", schedule);
      if (frame !== null) window.cancelAnimationFrame(frame);
      element.style.removeProperty(HOST_BADGE_CLEARANCE_PROPERTY);
    };
  }, [enabled, ref]);
}

