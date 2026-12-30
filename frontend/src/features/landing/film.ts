import { clamp, cubicInOut, mix, must, segment, settle, smoothBetween } from "./motion";
import { TERMS, type Term } from "./papers";
import { CANVAS_FONTS, CUE, EARLY, PatternScene, type Lens } from "./patternScene";

/**
 * The landing page's scroll-driven film: one lens travels from the O of the first wordmark,
 * through the four scenes, into the O of the last one. The page itself is ordinary markup
 * (Landing.tsx); this module only measures it and sets styles, and everything it shows depends
 * on the scroll position alone.
 */

/** The ring picture's size as laid out, and its glass radius as a share of it. */
const RING = 1100;
/** A smaller layout for a small ring, so its rim stays smooth. */
const SMALL_RING = 260;
const GLASS_SHARE = 0.862;

interface Circle {
  x: number;
  y: number;
  r: number;
}

/** Where a scene starts and how far it is scrolled, in pixels. */
interface Track {
  start: number;
  length: number;
}

const HINT = "Hold me over a word";

function setClip(el: HTMLElement, { x, y, r }: Circle) {
  el.style.clipPath = `circle(${String(Math.max(0, r))}px at ${String(x)}px ${String(y)}px)`;
}

/**
 * Starts the film on the page under `root` and returns the function that stops it.
 * `still` is for reduced motion: the scenes stand one after another, finished.
 */
export function startFilm(root: HTMLElement, still: boolean): () => void {
  const find = (selector: string) => must(root.querySelector<HTMLElement>(selector));
  const all = (selector: string) => [...root.querySelectorAll<HTMLElement>(selector)];

  const canvas = must(root.querySelector<HTMLCanvasElement>("#pattern-canvas"));
  const cx = canvas.getContext("2d");
  if (cx === null) return () => undefined;

  const wall = find("#wall");
  const meaning = find("#mean");
  const nav = find(".nav");
  const navLinks = [...nav.children].filter((el) => el instanceof HTMLElement);
  const ring = find("#ring");
  const opening = find("#top .clr");
  const paper = find("#paper");
  const plain = find("#plain");
  const plainNote = find("#plain .note");
  const word = find(".quote em");
  const quieter = all(".quote > span:nth-child(-n + 2), .quote i, #paper .note, #paper .label");
  const answer = all(".answer b");
  const sections = all("section");
  const scene = new PatternScene(
    {
      field: find("#field"),
      canvas,
      loose: find("#loose"),
      headline: find("#fp"),
      headlineWords: find("#fp b"),
      count: find("#field .count"),
    },
    cx,
    still,
    wake,
  );

  let W = 1;
  let H = 1;
  let tracks: Track[] = [];
  let marks: Circle[] = [];
  let focus: Circle = { x: 0, y: 0, r: 1 };
  let stale = true;
  let request = 0;
  let previous = 0;

  let held: { button: HTMLElement; term: Term } | null = null;
  let pointer: { x: number; y: number } | null = null;
  let last: Circle | null = null;
  let returning = false;

  function wake() {
    if (request === 0) request = requestAnimationFrame(frame);
  }

  function layout() {
    W = document.documentElement.clientWidth;
    H = find(".pin").offsetHeight;
    tracks = sections.map((el, i) => {
      // The third scene is already in place while the second one opens onto it.
      const early = i === 2 && !still ? EARLY * H : 0;
      return {
        start: el.offsetTop + early,
        length: Math.max(1, el.offsetHeight - H) - early,
      };
    });
    marks = all(".mark svg").map((el) => {
      const box = el.getBoundingClientRect();
      const pin = must(el.closest(".pin")).getBoundingClientRect();
      return {
        x: box.left + (box.width * 153) / 624,
        y: box.top - pin.top + box.height * 0.5,
        r: box.height * 0.455,
      };
    });
    paper.style.transform = "none";
    const a = word.getBoundingClientRect();
    const b = paper.getBoundingClientRect();
    focus = {
      x: a.left + a.width * 0.5,
      y: a.top - b.top + a.height * 0.42,
      r: Math.min(a.width * 0.64, H * 0.26, W * 0.4),
    };
    scene.layout(W, H);
    stale = false;
  }

  /** The lens held over a word of the first screen. */
  function overWord(button: HTMLElement): Circle {
    const box = button.getBoundingClientRect();
    const touch = W <= 800 || window.matchMedia("(pointer: coarse)").matches;
    const r = Math.min(W * 0.433, H * 0.356, Math.max(139, W * 0.102));
    const size = `${String(r * 2)}px`;
    meaning.style.width = size;
    meaning.style.height = size;
    meaning.style.padding = `${String(r * 0.34)}px`;
    meaning.style.fontSize = `${String(Math.min(20, r * 0.119))}px`;
    if (touch) {
      const y = box.top > H * 0.5 ? box.top - r - 12 : box.bottom + r + 12;
      return { x: W / 2, y: clamp(y, r + 6, H - r - 6), r };
    }
    return {
      x: clamp(pointer?.x ?? box.left + box.width / 2, r + 10, W - r - 10),
      y: clamp(pointer?.y ?? box.top, r + 10, H - r - 10),
      r,
    };
  }

  /** Scene 01: the lens on the wordmark, over a word, or growing to open the scene. */
  function firstScene(y: number, elapsed: number, holding: boolean, progress: number): Circle {
    const home = must(marks[0]);
    const opened = smoothBetween(progress, 0.12, 0.84);
    let lens: Circle =
      holding && held !== null
        ? overWord(held.button)
        : {
            x: mix(home.x, W / 2, opened),
            y: mix(home.y, H / 2, opened),
            r: mix(home.r, Math.hypot(W, H) * 0.56, opened),
          };
    if (still) return lens;
    if (y >= must(tracks[1]).start) {
      setClip(opening, { x: W / 2, y: H / 2, r: Math.hypot(W, H) });
      return lens;
    }
    if ((holding || returning) && last !== null && progress < 0.1) {
      const t = 1 - Math.exp(-elapsed / 65);
      lens = { x: mix(last.x, lens.x, t), y: mix(last.y, lens.y, t), r: mix(last.r, lens.r, t) };
      const moved =
        Math.abs(lens.x - last.x) + Math.abs(lens.y - last.y) + Math.abs(lens.r - last.r);
      if (moved > 0.04) wake();
      else returning = false;
    }
    if (holding) returning = true;
    last = lens;
    setClip(opening, { ...lens, r: opened > 0 ? lens.r : 0 });
    return lens;
  }

  /** Scene 03: from the paper's sentence to plain language, through one word. */
  function thirdScene(y: number, progress: number, view: Lens | null): Circle {
    const track = must(tracks[2]);
    const arriving =
      view !== null && y < track.start
        ? settle(segment((y - must(tracks[1]).start) / H, CUE.open[0] + 0.12, CUE.open[1]))
        : 1;
    paper.style.opacity = String(arriving);
    paper.style.transform = arriving < 1 ? `scale(${String(1.09 - 0.09 * arriving)})` : "none";
    const into = smoothBetween(progress, 0.09, 0.31);
    const open = smoothBetween(progress, 0.397, 0.703);
    const fade = smoothBetween(progress, 0.14, 0.35);
    for (const el of quieter) el.style.opacity = String(1 - 0.85 * fade);
    word.style.opacity = String(1 - smoothBetween(progress, 0.385, 0.425));
    const lens = {
      x: mix(mix(W * 0.83, focus.x, into), W * 0.5, open),
      y: mix(mix(H * 0.83, focus.y, into), H * 0.5, open),
      r: focus.r * into + (Math.hypot(W, H) * 0.6 - focus.r) * open,
    };
    setClip(plain, { ...lens, r: lens.r * smoothBetween(progress, 0.395, 0.5) });
    answer.forEach((line, i) => {
      const up = cubicInOut(clamp((progress - 0.485 - i * 0.073) / 0.155));
      line.style.transform = `translateY(${String(110 * (1 - up))}%)`;
    });
    plainNote.style.opacity = String(smoothBetween(progress, 0.76, 0.86));
    return lens;
  }

  /** The menu stays readable on whatever colour is behind it. */
  function colourNav(y: number, progress: number, view: Lens | null) {
    const inside = y >= must(tracks[2]).start - 40 && y < must(tracks[3]).start;
    const onDark = inside && (still ? plain.getBoundingClientRect().top > 40 : progress < 0.61);
    nav.style.color = onDark ? "var(--blush)" : "var(--oxblood)";
    navLinks.forEach((link, i) => {
      const x = W * (i === 0 ? 0.05 : 0.94);
      const overHole =
        y < must(tracks[2]).start &&
        view?.hole === true &&
        Math.hypot(x - view.x, 40 - view.y) < view.r;
      link.style.color = overHole ? "var(--blush)" : "";
    });
  }

  function moveRing({ x, y, r }: Circle, fine: boolean) {
    const base = fine && r < 95 ? SMALL_RING : RING;
    const scale = ((r * 2) / GLASS_SHARE / base) * 1.03;
    if (ring.offsetWidth !== base) {
      ring.style.width = ring.style.height = `${String(base)}px`;
      ring.style.filter = base === RING ? "" : "drop-shadow(0 5px 6px rgba(40,0,8,.34))";
    }
    const at = (v: number) => `${String(v - (base / 2) * scale)}px`;
    ring.style.transform = `translate3d(${at(x)},${at(y)},0) scale(${String(scale)})`;
  }

  function frame(now: number) {
    request = 0;
    if (stale) layout();
    const elapsed = Math.min(55, now - previous || 16);
    previous = now;
    const y = window.scrollY;
    const progress = (i: number) => {
      const track = must(tracks[i]);
      return clamp((y - track.start) / track.length);
    };
    const [first, third, end] = [progress(0), progress(2), progress(3)];

    const holding = held !== null && first < 0.08 && y < 50;
    meaning.style.opacity = holding ? "1" : "0";
    let lens = firstScene(y, elapsed, holding, first);
    if (holding) {
      const at = (v: number) => `${String(v - lens.r)}px`;
      meaning.style.transform = `translate(${at(lens.x)},${at(lens.y)})`;
    }

    const view = scene.draw(y - must(tracks[1]).start);
    if (view !== null) lens = view;
    if (!still) {
      const focused = thirdScene(y, third, view);
      if (y >= must(tracks[2]).start) lens = focused;
      if (y >= must(tracks[3]).start) {
        const home = must(marks[1]);
        const t = smoothBetween(end, 0, 0.76);
        lens = {
          x: mix(W * 0.5, home.x, t),
          y: mix(H * 0.5, home.y, t),
          r: mix(Math.hypot(W, H) * 0.59, home.r, t),
        };
      }
    }
    colourNav(y, third, view);
    const seen = !still && lens.r > 2 && lens.r < Math.hypot(W, H) * 0.57;
    ring.style.visibility = seen ? "visible" : "hidden";
    moveRing(lens, view !== null);
  }

  function showMeaning(term: Term | null) {
    const text = document.createElement("span");
    if (term === null) {
      text.textContent = HINT;
      meaning.replaceChildren(text);
      return;
    }
    const name = document.createElement("b");
    name.textContent = term.term;
    text.textContent = term.meaning;
    meaning.replaceChildren(name, text);
  }

  function hold(button: HTMLElement, term: Term) {
    held?.button.classList.remove("hit");
    held = { button, term };
    wall.classList.add("on");
    button.classList.add("hit");
    showMeaning(term);
    wake();
  }

  function release() {
    held?.button.classList.remove("hit");
    held = null;
    wall.classList.remove("on");
    showMeaning(null);
    wake();
  }

  const listening = new AbortController();
  const { signal } = listening;

  all("#wall button").forEach((button, i) => {
    const term = must(TERMS[i]);
    for (const event of ["pointerenter", "focus", "click"]) {
      button.addEventListener(
        event,
        () => {
          hold(button, term);
        },
        { signal },
      );
    }
  });
  wall.addEventListener(
    "pointermove",
    (event) => {
      pointer = { x: event.clientX, y: event.clientY };
      wake();
    },
    { signal },
  );
  wall.addEventListener(
    "pointerleave",
    (event) => {
      if (event.pointerType !== "touch") release();
    },
    { signal },
  );
  wall.addEventListener(
    "focusin",
    () => {
      pointer = null;
      wake();
    },
    { signal },
  );
  wall.addEventListener(
    "focusout",
    () => {
      if (!wall.matches(":hover")) release();
    },
    { signal },
  );
  document.addEventListener(
    "click",
    (event) => {
      if (event.target instanceof Node && !wall.contains(event.target)) release();
    },
    { signal },
  );
  document.addEventListener(
    "keydown",
    (event) => {
      if (event.key === "Escape") release();
    },
    { signal },
  );
  const remeasure = () => {
    stale = true;
    wake();
  };
  window.addEventListener("scroll", wake, { passive: true, signal });
  window.addEventListener("resize", remeasure, { signal });
  // Titles are measured, so they are set again once the typefaces are in.
  void Promise.all(CANVAS_FONTS.map((font) => document.fonts.load(font)))
    .then(() => document.fonts.ready)
    .catch(() => undefined)
    .then(() => {
      if (!signal.aborted) remeasure();
    });

  showMeaning(null);
  wake();
  return () => {
    listening.abort();
    cancelAnimationFrame(request);
  };
}
