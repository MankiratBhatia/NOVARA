export interface Spot {
  left: number;
  top: number;
  width: number;
  height: number;
}

export type Spots = ReadonlyMap<string, Spot>;

/** The places of every `[data-spot]` element on the desk, before any turning or lifting. */
export function measure(desk: HTMLElement): Spots {
  const spots = new Map<string, Spot>();
  for (const el of desk.querySelectorAll<HTMLElement>("[data-spot]")) {
    let left = 0;
    let top = 0;
    for (
      let at: Element | null = el;
      at instanceof HTMLElement && at !== desk;
      at = at.offsetParent
    ) {
      left += at.offsetLeft;
      top += at.offsetTop;
    }
    spots.set(el.dataset.spot ?? "", {
      left,
      top,
      width: el.offsetWidth,
      height: el.offsetHeight,
    });
  }
  return spots;
}
