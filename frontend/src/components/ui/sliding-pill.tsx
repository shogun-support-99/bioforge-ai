import { useLayoutEffect, useState, type CSSProperties, type RefObject } from "react";
import { cn } from "@/lib/utils";

type Props = {
  containerRef: RefObject<HTMLElement>;
  selector?: string;
  className?: string;
};

/** A single measured highlight that glides between tabs/nav items, including wrapped rows. */
export function SlidingPill({
  containerRef,
  selector = '[data-state="active"], [aria-current="page"], [aria-selected="true"]',
  className,
}: Props) {
  const [style, setStyle] = useState<CSSProperties>({ opacity: 0 });

  useLayoutEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    let frame = 0;
    const update = () => {
      window.cancelAnimationFrame(frame);
      frame = window.requestAnimationFrame(() => {
        const active = container.querySelector<HTMLElement>(selector);
        if (!active || active.offsetParent === null) {
          setStyle((current) => ({ ...current, opacity: 0 }));
          return;
        }
        const root = container.getBoundingClientRect();
        const rect = active.getBoundingClientRect();
        setStyle({
          width: rect.width,
          height: rect.height,
          transform: `translate(${rect.left - root.left + container.scrollLeft}px, ${rect.top - root.top + container.scrollTop}px)`,
          opacity: 1,
        });
      });
    };
    update();
    const mutations = new MutationObserver(update);
    mutations.observe(container, { subtree: true, childList: true, attributes: true, attributeFilter: ["aria-selected", "aria-current", "data-state", "class"] });
    const resize = new ResizeObserver(update);
    resize.observe(container);
    window.addEventListener("resize", update);
    void document.fonts?.ready.then(update);
    return () => {
      window.cancelAnimationFrame(frame);
      mutations.disconnect();
      resize.disconnect();
      window.removeEventListener("resize", update);
    };
  }, [containerRef, selector]);

  return <span aria-hidden="true" className={cn("bf-active-pill left-0 top-0", className)} style={style} />;
}
