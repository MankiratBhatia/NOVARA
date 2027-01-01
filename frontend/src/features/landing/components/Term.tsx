import { useEffect, useId, useRef, useState } from "react";

/**
 * A technical word with its meaning under a small lens: on hover, on focus and on tap. The
 * meaning is the button's description, so a screen reader reads it with the word.
 */
export function Term({ children, meaning }: { children: string; meaning: string }) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const note = useRef<HTMLSpanElement>(null);

  // Keeps the note inside the window: it is centred on its word, which may stand near an edge.
  useEffect(() => {
    const el = note.current;
    if (!open || el === null) return;
    el.style.setProperty("--shift", "0px");
    const { left, right } = el.getBoundingClientRect();
    const width = document.documentElement.clientWidth;
    const shift = left < 12 ? 12 - left : right > width - 12 ? width - 12 - right : 0;
    el.style.setProperty("--shift", `${String(Math.round(shift))}px`);
    const close = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("keydown", close);
    };
  }, [open]);

  return (
    <span
      className="term"
      onPointerEnter={(e) => {
        if (e.pointerType === "mouse") setOpen(true);
      }}
      onPointerLeave={(e) => {
        if (e.pointerType === "mouse") setOpen(false);
      }}
    >
      <button
        type="button"
        aria-describedby={id}
        onClick={() => {
          setOpen(true);
        }}
        onFocus={() => {
          setOpen(true);
        }}
        onBlur={() => {
          setOpen(false);
        }}
      >
        {children}
      </button>
      <span ref={note} id={id} role="tooltip" className="term-note" data-open={open || undefined}>
        {meaning}
      </span>
    </span>
  );
}
