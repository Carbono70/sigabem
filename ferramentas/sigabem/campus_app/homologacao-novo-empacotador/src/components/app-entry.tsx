import { useEffect, useRef, useState, type ReactNode } from "react";

export const APP_ENTRY_DURATION_MS = 1160;

/** Mounted at the persistent root: one opening per document, never per route. */
export function AppEntry({ children }: { children: ReactNode }) {
  const [visible, setVisible] = useState(true);
  const overlay = useRef<HTMLDivElement>(null);
  const logo = useRef<HTMLImageElement>(null);

  useEffect(() => {
    const preference = window.matchMedia("(prefers-reduced-motion: reduce)");
    const dismiss = () => setVisible(false);
    if (preference.matches) {
      dismiss();
      return;
    }
    // Size the camera movement from the actual viewport so the central white
    // node covers every corner, including landscape and desktop displays.
    const sizeZoom = () => {
      if (!overlay.current || !logo.current) return;
      const viewport = overlay.current.getBoundingClientRect();
      const width = viewport.width || window.innerWidth;
      const height = viewport.height || window.innerHeight;
      const logoWidth = logo.current.getBoundingClientRect().width || Math.min(width * .68, 280, height * .72 * 400 / 520);
      const radius = 27 * logoWidth / 400;
      const scale = Math.hypot(width / 2, height / 2) / radius + 2;
      logo.current.style.setProperty("--entry-zoom-increment", String(scale - 1));
      logo.current.style.setProperty("--entry-zoom-shift", `${60 * logoWidth / 400}px`);
    };
    sizeZoom();
    window.addEventListener("resize", sizeZoom);
    const timer = window.setTimeout(dismiss, APP_ENTRY_DURATION_MS);
    const onPreference = (event: MediaQueryListEvent) => {
      if (event.matches) dismiss();
    };
    preference.addEventListener("change", onPreference);
    return () => {
      window.clearTimeout(timer);
      preference.removeEventListener("change", onPreference);
      window.removeEventListener("resize", sizeZoom);
    };
  }, []);

  return <>
    <div className="entry-content" inert={visible} aria-hidden={visible || undefined}>{children}</div>
    {visible && <div ref={overlay} className="app-entry" aria-hidden="true">
      <img ref={logo} src="/brand/sigabem-abertura.svg" alt="" width={400} height={520} fetchPriority="high" />
    </div>}
  </>;
}
