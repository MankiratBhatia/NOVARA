import type { Place } from "./useMapView";

const nameOf = (b: Element) => b.getAttribute("aria-label") ?? b.textContent;

/** Where the reader is in the Inspector: how far down, and on which button. */
export function presentPlace(): Place {
  const body = document.querySelector<HTMLElement>(".inspector-body");
  const scroller = body?.closest<HTMLElement>(".overflow-y-auto");
  const buttons = [...(body?.querySelectorAll("button") ?? [])];
  const on = buttons.find((b) => b === document.activeElement);
  const name = on === undefined ? null : nameOf(on);
  return {
    scroll: scroller?.scrollTop ?? 0,
    button:
      on === undefined || name === null
        ? null
        : { name, nth: buttons.filter((b) => nameOf(b) === name).indexOf(on) },
  };
}

/** Puts the reader back there; without a place, at the top. */
export function returnTo(scroller: HTMLElement, place: Place | null) {
  if (place?.button != null) {
    const { name, nth } = place.button;
    const same = [...scroller.querySelectorAll("button")].filter((b) => nameOf(b) === name);
    (same[nth] ?? same[0])?.focus({ preventScroll: true });
  }
  scroller.scrollTop = place?.scroll ?? 0;
}
